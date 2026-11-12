"""allow per-note results for course attempts

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
"""

from typing import Sequence, Union

from alembic import op
import app
import sqlalchemy as sa


revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, Sequence[str], None] = "b2c3d4e5f6a7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("practice_note_results") as batch:
        batch.alter_column(
            "practice_session_id",
            existing_type=app.models.json_type.ConditionalUUID(),
            nullable=True,
        )
        batch.add_column(sa.Column(
            "course_attempt_id",
            app.models.json_type.ConditionalUUID(),
            nullable=True,
        ))
        batch.create_foreign_key(
            "fk_practice_note_results_course_attempt_id",
            "course_attempts",
            ["course_attempt_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.create_index("ix_practice_note_results_course_attempt_id", ["course_attempt_id"])


def downgrade() -> None:
    with op.batch_alter_table("practice_note_results") as batch:
        batch.drop_index("ix_practice_note_results_course_attempt_id")
        batch.drop_constraint("fk_practice_note_results_course_attempt_id", type_="foreignkey")
        batch.drop_column("course_attempt_id")
        batch.alter_column(
            "practice_session_id",
            existing_type=app.models.json_type.ConditionalUUID(),
            nullable=False,
        )
