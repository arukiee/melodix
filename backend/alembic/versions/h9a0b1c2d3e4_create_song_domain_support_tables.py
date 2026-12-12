"""Attach song metadata tables to the canonical songs model."""

import sqlalchemy as sa
from alembic import op

from app.core.database import Base
from app.models.json_type import ConditionalUUID
import app.models.songs  # register the supporting song tables

revision = "h9a0b1c2d3e4"
down_revision = "g8b9c0d1e2f3"
branch_labels = None
depends_on = None

TABLE_NAMES = (
    "instrument", "genre", "language", "technique", "articulation",
    "dynamic_marking", "error_type", "skill", "song_skill", "song_file",
    "song_difficulty", "song_technique", "song_event", "song_ground_truth_meta",
    "song_analytics",
)


def upgrade() -> None:
    with op.batch_alter_table("songs") as batch:
        batch.add_column(sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch.add_column(sa.Column("created_by", ConditionalUUID(), nullable=True))
        batch.create_foreign_key("fk_songs_created_by_users", "users", ["created_by"], ["id"])
        batch.add_column(sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_songs_is_public", "songs", ["is_public"])
    op.create_index("ix_songs_created_by", "songs", ["created_by"])
    tables = [Base.metadata.tables[name] for name in TABLE_NAMES]
    Base.metadata.create_all(bind=op.get_bind(), tables=tables, checkfirst=True)


def downgrade() -> None:
    tables = [Base.metadata.tables[name] for name in TABLE_NAMES]
    Base.metadata.drop_all(bind=op.get_bind(), tables=tables, checkfirst=True)
    op.drop_index("ix_songs_created_by", table_name="songs")
    op.drop_index("ix_songs_is_public", table_name="songs")
    with op.batch_alter_table("songs") as batch:
        batch.drop_constraint("fk_songs_created_by_users", type_="foreignkey")
        batch.drop_column("deleted_at")
        batch.drop_column("published_at")
        batch.drop_column("created_by")
        batch.drop_column("is_public")
