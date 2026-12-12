"""Track today's practice seconds per student for the Daily Goal."""

from alembic import op
import sqlalchemy as sa

revision = "j1c2d3e4f5a6"
down_revision = "i0b1c2d3e4f5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("user_stats") as batch:
        batch.add_column(sa.Column("practice_seconds_today", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("practice_date", sa.Date(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("user_stats") as batch:
        batch.drop_column("practice_date")
        batch.drop_column("practice_seconds_today")
