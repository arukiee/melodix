"""Store each student's last-seen UTC offset on the profile.

Revision ID: m4f5a6b7c8d9
Revises: l3e4f5a6b7c8
"""
from alembic import op
import sqlalchemy as sa

revision = "m4f5a6b7c8d9"
down_revision = "l3e4f5a6b7c8"
branch_labels = None
depends_on = None


def upgrade():
    # NULL until the practice clock reports an offset; readers fall back to UTC.
    with op.batch_alter_table("profiles") as batch:
        batch.add_column(sa.Column("tz_offset_minutes", sa.Integer(), nullable=True))


def downgrade():
    with op.batch_alter_table("profiles") as batch:
        batch.drop_column("tz_offset_minutes")
