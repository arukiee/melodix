"""add data-driven content to curriculum exercises

Revision ID: d4e5f6a7b8c9
Revises: c1d2e3f4a5b6
"""

from typing import Sequence, Union

from alembic import op
import app
import sqlalchemy as sa


revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, Sequence[str], None] = "c1d2e3f4a5b6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "curriculum_exercises",
        sa.Column("content", app.models.json_type.ConditionalJSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("curriculum_exercises", "content")
