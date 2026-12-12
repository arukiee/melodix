"""store performance recordings with assignment submissions

Revision ID: e7f8a9b0c1d2
Revises: c3d4e5f6a7b8
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e7f8a9b0c1d2"
down_revision: Union[str, Sequence[str], None] = "c3d4e5f6a7b8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("assignment_submissions", sa.Column("audio_object_name", sa.String(length=512), nullable=True))
    op.add_column("assignment_submissions", sa.Column("audio_content_type", sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column("assignment_submissions", "audio_content_type")
    op.drop_column("assignment_submissions", "audio_object_name")
