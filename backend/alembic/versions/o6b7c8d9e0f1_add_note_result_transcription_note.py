"""Link each practice note result to the song note it was for.

Revision ID: o6b7c8d9e0f1
Revises: n5a6b7c8d9e0
"""
from alembic import op
import sqlalchemy as sa

revision = "o6b7c8d9e0f1"
down_revision = "n5a6b7c8d9e0"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("practice_note_results") as batch:
        batch.add_column(sa.Column("transcription_note_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_practice_note_results_transcription_note_id", "transcription_notes",
            ["transcription_note_id"], ["id"], ondelete="SET NULL",
        )
        batch.create_index("ix_practice_note_results_transcription_note_id", ["transcription_note_id"])


def downgrade():
    with op.batch_alter_table("practice_note_results") as batch:
        batch.drop_index("ix_practice_note_results_transcription_note_id")
        batch.drop_constraint("fk_practice_note_results_transcription_note_id", type_="foreignkey")
        batch.drop_column("transcription_note_id")
