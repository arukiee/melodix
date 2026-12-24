"""Keep Standard evidence separate from historical lesson runs."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "s0f1a2b3c4d5"
down_revision = "r9e0f1a2b3c4"
branch_labels = None
depends_on = None


def upgrade():
    uid = sa.String(36).with_variant(postgresql.UUID(as_uuid=True), "postgresql")
    data = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    op.create_table(
        "course_song_takes",
        sa.Column("id", uid, primary_key=True),
        sa.Column("user_id", uid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lesson_id", uid, sa.ForeignKey("curriculum_lessons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("tolerance_ms", sa.Integer, nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evidence", data),
        sa.Column("result", data),
    )


def downgrade():
    op.drop_table("course_song_takes")
