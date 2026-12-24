"""Optional recipient and private assignment question."""

from alembic import op
import sqlalchemy as sa
from app.models.json_type import ConditionalUUID

revision = "p7c8d9e0f1a2"
down_revision = "o6b7c8d9e0f1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("class_song_assignments", sa.Column("target_student_id", ConditionalUUID))
    op.add_column("assignment_submissions", sa.Column("student_question", sa.Text()))
    op.add_column("assignment_submissions", sa.Column("teacher_reply", sa.Text()))


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM class_song_assignments WHERE target_student_id IS NOT NULL LIMIT 1")).first():
        raise RuntimeError("Downgrade would make individual assignments visible to the whole class")
    op.drop_column("assignment_submissions", "teacher_reply")
    op.drop_column("assignment_submissions", "student_question")
    op.drop_column("class_song_assignments", "target_student_id")
