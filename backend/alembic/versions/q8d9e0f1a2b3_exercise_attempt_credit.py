"""Partial credit (0 to 1) for an exercise answer, used by pilot pattern cards."""

from alembic import op
import sqlalchemy as sa

revision = "q8d9e0f1a2b3"
down_revision = "p7c8d9e0f1a2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("user_exercise_attempts", sa.Column("credit", sa.Float()))


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM user_exercise_attempts WHERE credit IS NOT NULL LIMIT 1")).first():
        raise RuntimeError("Downgrade would drop partial credit and change saved pilot run scores")
    op.drop_column("user_exercise_attempts", "credit")
