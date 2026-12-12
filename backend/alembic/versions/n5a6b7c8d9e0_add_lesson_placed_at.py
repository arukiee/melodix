"""Track placement separately from a completed lesson run.

Revision ID: n5a6b7c8d9e0
Revises: m4f5a6b7c8d9
"""
from alembic import op
import sqlalchemy as sa

revision = "n5a6b7c8d9e0"
down_revision = "m4f5a6b7c8d9"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("course_lesson_progress", sa.Column("placed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.execute(sa.text(
        "UPDATE course_lesson_progress SET status = 'locked' "
        "WHERE placed_at IS NOT NULL AND completed_at IS NULL AND status = 'completed'"
    ))
    with op.batch_alter_table("course_lesson_progress") as batch:
        batch.drop_column("placed_at")
