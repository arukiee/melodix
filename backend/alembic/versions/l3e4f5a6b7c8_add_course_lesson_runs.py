"""Record each lesson run and per-answer response times for course lessons."""

from alembic import op
import sqlalchemy as sa

import app

revision = "l3e4f5a6b7c8"
down_revision = "k2d3e4f5a6b7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "course_lesson_runs",
        sa.Column("id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("user_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("lesson_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("stars", sa.Integer(), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["lesson_id"], ["curriculum_lessons.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in ("user_id", "lesson_id", "created_at"):
        op.create_index(f"ix_course_lesson_runs_{col}", "course_lesson_runs", [col])
    with op.batch_alter_table("course_lesson_attempts") as batch:
        batch.add_column(sa.Column("response_time_ms", sa.Integer(), nullable=True))
    # Section-one lessons used to send a placeholder 0 ms; that was never a measurement.
    op.execute("UPDATE course_attempts SET response_time_ms = NULL WHERE response_time_ms = 0")


def downgrade() -> None:
    # The placeholder zeros are not restored: they carried no information.
    with op.batch_alter_table("course_lesson_attempts") as batch:
        batch.drop_column("response_time_ms")
    for col in ("user_id", "lesson_id", "created_at"):
        op.drop_index(f"ix_course_lesson_runs_{col}", table_name="course_lesson_runs")
    op.drop_table("course_lesson_runs")
