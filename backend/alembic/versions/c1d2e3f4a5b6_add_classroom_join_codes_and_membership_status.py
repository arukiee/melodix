"""add_classroom_join_codes_and_membership_status

Revision ID: c1d2e3f4a5b6
Revises: a0d09cad9ea9
Create Date: 2026-11-11 16:33:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c1d2e3f4a5b6'
down_revision: Union[str, Sequence[str], None] = 'a0d09cad9ea9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # SQLite needs batch mode for ALTER TABLE
    with op.batch_alter_table('classrooms') as batch_op:
        batch_op.add_column(sa.Column('description', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('level', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('join_code', sa.String(length=12), nullable=True))
        batch_op.add_column(sa.Column('join_code_enabled', sa.Boolean(), server_default='1', nullable=True))
        batch_op.add_column(sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.create_index('ix_classrooms_join_code', ['join_code'], unique=True)

    with op.batch_alter_table('class_memberships') as batch_op:
        batch_op.add_column(sa.Column('status', sa.String(length=20), server_default='active', nullable=True))
        batch_op.add_column(sa.Column('joined_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('class_memberships') as batch_op:
        batch_op.drop_column('joined_at')
        batch_op.drop_column('status')

    with op.batch_alter_table('classrooms') as batch_op:
        batch_op.drop_index('ix_classrooms_join_code')
        batch_op.drop_column('updated_at')
        batch_op.drop_column('join_code_enabled')
        batch_op.drop_column('join_code')
        batch_op.drop_column('level')
        batch_op.drop_column('description')
