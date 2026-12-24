"""add classroom archival and submission links

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
"""

from typing import Sequence, Union
import secrets

from alembic import op
import sqlalchemy as sa
from app.models.json_type import ConditionalUUID


revision: str = "e5f6a7b8c9d0"
down_revision: Union[str, Sequence[str], None] = "d4e5f6a7b8c9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("classrooms") as batch_op:
        batch_op.add_column(sa.Column("is_archived", sa.Boolean(), server_default="0", nullable=False))
        batch_op.add_column(sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_index("ix_classrooms_is_archived", ["is_archived"], unique=False)

    with op.batch_alter_table("class_song_assignments") as batch_op:
        batch_op.create_index("ix_class_song_assignments_assigned_by", ["assigned_by"], unique=False)

    with op.batch_alter_table("assignment_submissions") as batch_op:
        batch_op.add_column(sa.Column("practice_session_id", ConditionalUUID(), nullable=True))
        batch_op.create_index(
            "ix_assignment_submissions_practice_session_id",
            ["practice_session_id"],
            unique=False,
        )
        batch_op.create_foreign_key(
            "fk_assignment_submissions_practice_session_id",
            "practice_sessions",
            ["practice_session_id"],
            ["id"],
            ondelete="SET NULL",
        )

    connection = op.get_bind()
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    existing_codes = {
        str(row[0]).strip().upper()
        for row in connection.execute(
            sa.text("SELECT join_code FROM classrooms WHERE join_code IS NOT NULL")
        ).fetchall()
    }
    classrooms = connection.execute(
        sa.text("SELECT id FROM classrooms WHERE join_code IS NULL OR trim(join_code) = ''")
    ).fetchall()
    for (classroom_id,) in classrooms:
        while True:
            code = "".join(secrets.choice(alphabet) for _ in range(8))
            if code not in existing_codes:
                break
        existing_codes.add(code)
        connection.execute(
            sa.text("UPDATE classrooms SET join_code = :join_code WHERE id = :id"),
            {"join_code": code, "id": classroom_id},
        )

    connection.execute(
        sa.text(
            "UPDATE assignment_submissions "
            "SET status = 'not_started' "
            "WHERE status IS NULL OR status = 'pending'"
        )
    )


def downgrade() -> None:
    with op.batch_alter_table("assignment_submissions") as batch_op:
        batch_op.drop_constraint("fk_assignment_submissions_practice_session_id", type_="foreignkey")
        batch_op.drop_index("ix_assignment_submissions_practice_session_id")
        batch_op.drop_column("practice_session_id")
    with op.batch_alter_table("class_song_assignments") as batch_op:
        batch_op.drop_index("ix_class_song_assignments_assigned_by")
    with op.batch_alter_table("classrooms") as batch_op:
        batch_op.drop_index("ix_classrooms_is_archived")
        batch_op.drop_column("archived_at")
        batch_op.drop_column("is_archived")
