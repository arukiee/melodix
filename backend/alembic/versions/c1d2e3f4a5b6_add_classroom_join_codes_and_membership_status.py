"""add_classroom_join_codes_and_membership_status

Revision ID: c1d2e3f4a5b6
Revises: a0d09cad9ea9
Create Date: 2026-11-11 16:33:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import secrets


# revision identifiers, used by Alembic.
revision: str = 'c1d2e3f4a5b6'
down_revision: Union[str, Sequence[str], None] = 'a0d09cad9ea9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

    with op.batch_alter_table('classrooms') as batch_op:
        batch_op.add_column(sa.Column('description', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('level', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('join_code', sa.String(length=12), nullable=True))
        batch_op.add_column(sa.Column('join_code_enabled', sa.Boolean(), server_default='1', nullable=True))
        batch_op.add_column(sa.Column('is_archived', sa.Boolean(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.create_index('ix_classrooms_join_code', ['join_code'], unique=True)
        batch_op.create_index('ix_classrooms_is_archived', ['is_archived'], unique=False)

    with op.batch_alter_table('class_memberships') as batch_op:
        batch_op.add_column(sa.Column('status', sa.String(length=20), server_default='active', nullable=True))
        batch_op.add_column(sa.Column('joined_at', sa.DateTime(timezone=True), nullable=True))

    with op.batch_alter_table('class_song_assignments') as batch_op:
        batch_op.create_index('ix_class_song_assignments_assigned_by', ['assigned_by'], unique=False)

    with op.batch_alter_table('assignment_submissions') as batch_op:
        batch_op.add_column(sa.Column('practice_session_id', sa.String(length=36), nullable=True))
        batch_op.create_index('ix_assignment_submissions_practice_session_id', ['practice_session_id'], unique=False)
        batch_op.create_foreign_key(
            'fk_assignment_submissions_practice_session_id',
            'practice_sessions',
            ['practice_session_id'],
            ['id'],
            ondelete='SET NULL',
        )

    connection = op.get_bind()
    existing_codes = set()
    classrooms = connection.execute(
        sa.text("SELECT id, join_code FROM classrooms")
    ).fetchall()
    for classroom_id, join_code in classrooms:
        if join_code:
            existing_codes.add(join_code.upper().strip())
            continue
        while True:
            generated = "".join(secrets.choice(alphabet) for _ in range(8))
            if generated not in existing_codes:
                break
        existing_codes.add(generated)
        connection.execute(
            sa.text("UPDATE classrooms SET join_code = :join_code WHERE id = :id"),
            {"join_code": generated, "id": classroom_id},
        )
    connection.execute(
        sa.text("UPDATE assignment_submissions SET status = 'not_started' WHERE status IS NULL OR status = 'pending'")
    )

def downgrade() -> None:
    with op.batch_alter_table('assignment_submissions') as batch_op:
        batch_op.drop_constraint('fk_assignment_submissions_practice_session_id', type_='foreignkey')
        batch_op.drop_index('ix_assignment_submissions_practice_session_id')
        batch_op.drop_column('practice_session_id')

    with op.batch_alter_table('class_memberships') as batch_op:
        batch_op.drop_column('joined_at')
        batch_op.drop_column('status')

    with op.batch_alter_table('class_song_assignments') as batch_op:
        batch_op.drop_index('ix_class_song_assignments_assigned_by')

    with op.batch_alter_table('classrooms') as batch_op:
        batch_op.drop_index('ix_classrooms_join_code')
        batch_op.drop_index('ix_classrooms_is_archived')
        batch_op.drop_column('updated_at')
        batch_op.drop_column('archived_at')
        batch_op.drop_column('is_archived')
        batch_op.drop_column('join_code_enabled')
        batch_op.drop_column('join_code')
        batch_op.drop_column('level')
        batch_op.drop_column('description')
