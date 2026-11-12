"""add indexes for classroom and learner lookups

Revision ID: a1b2c3d4e5f7
Revises: f6a7b8c9d0e1
"""

from typing import Sequence, Union

from alembic import op


revision: str = "a1b2c3d4e5f7"
down_revision: Union[str, Sequence[str], None] = "f6a7b8c9d0e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_classrooms_teacher_archived", "classrooms", ["teacher_id", "is_archived"])
    op.create_index("ix_class_memberships_class_status", "class_memberships", ["class_id", "status"])
    op.create_index("ix_class_memberships_user_status", "class_memberships", ["user_id", "status"])
    op.create_index("ix_class_song_assignments_class_due", "class_song_assignments", ["class_id", "due_date"])
    op.create_index("ix_assignment_submissions_assignment_status", "assignment_submissions", ["assignment_id", "status"])
    op.create_index("ix_song_learning_progress_user_song", "song_learning_progress", ["user_id", "song_id"], unique=True)
    op.create_index("ix_practice_sessions_user_created", "practice_sessions", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_practice_sessions_user_created", table_name="practice_sessions")
    op.drop_index("ix_song_learning_progress_user_song", table_name="song_learning_progress")
    op.drop_index("ix_assignment_submissions_assignment_status", table_name="assignment_submissions")
    op.drop_index("ix_class_song_assignments_class_due", table_name="class_song_assignments")
    op.drop_index("ix_class_memberships_user_status", table_name="class_memberships")
    op.drop_index("ix_class_memberships_class_status", table_name="class_memberships")
    op.drop_index("ix_classrooms_teacher_archived", table_name="classrooms")
    op.drop_index("ix_users_email", table_name="users")
