"""Check newly submitted recordings without inventing hashes for old files."""
from alembic import op
import sqlalchemy as sa

revision = "t1a2b3c4d5e6"
down_revision = "s0f1a2b3c4d5"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("assignment_submissions", sa.Column("audio_sha256", sa.String(64)))


def downgrade():
    op.drop_column("assignment_submissions", "audio_sha256")
