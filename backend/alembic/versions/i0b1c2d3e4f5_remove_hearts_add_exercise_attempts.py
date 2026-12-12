"""Record per-exercise mastery attempts."""

from alembic import op
import sqlalchemy as sa
import app

revision = "i0b1c2d3e4f5"
down_revision = "h9a0b1c2d3e4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_exercise_attempts",
        sa.Column("id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("user_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("exercise_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("skill_key", sa.String(length=120), nullable=False),
        sa.Column("correct", sa.Boolean(), nullable=False),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["exercise_id"], ["curriculum_exercises.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in ("user_id", "exercise_id", "skill_key", "attempted_at"):
        op.create_index(f"ix_user_exercise_attempts_{col}", "user_exercise_attempts", [col])


def downgrade() -> None:
    for col in ("user_id", "exercise_id", "skill_key", "attempted_at"):
        op.drop_index(f"ix_user_exercise_attempts_{col}", table_name="user_exercise_attempts")
    op.drop_table("user_exercise_attempts")
