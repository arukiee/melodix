"""Doubts: threaded questions from students to their class teacher; moves the one-off assignment questions in."""

import uuid
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa
from app.models.json_type import ConditionalUUID

revision = "r9e0f1a2b3c4"
down_revision = "q8d9e0f1a2b3"
branch_labels = None
depends_on = None


def upgrade():
    doubts = op.create_table(
        "doubts",
        sa.Column("id", ConditionalUUID, primary_key=True),
        sa.Column("class_id", ConditionalUUID, sa.ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("student_id", ConditionalUUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("assignment_id", ConditionalUUID, sa.ForeignKey("class_song_assignments.id", ondelete="SET NULL")),
        sa.Column("song_id", ConditionalUUID, sa.ForeignKey("songs.id", ondelete="SET NULL")),
        sa.Column("bar", sa.Integer()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )
    messages = op.create_table(
        "doubt_messages",
        sa.Column("id", ConditionalUUID, primary_key=True),
        sa.Column("doubt_id", ConditionalUUID, sa.ForeignKey("doubts.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("author_id", ConditionalUUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    subs = sa.table("assignment_submissions", sa.column("assignment_id", ConditionalUUID), sa.column("student_id", ConditionalUUID),
                    sa.column("student_question", sa.Text), sa.column("teacher_reply", sa.Text))
    assignments = sa.table("class_song_assignments", sa.column("id", ConditionalUUID), sa.column("class_id", ConditionalUUID),
                           sa.column("song_id", ConditionalUUID))
    classes = sa.table("classrooms", sa.column("id", ConditionalUUID), sa.column("teacher_id", ConditionalUUID))
    rows = op.get_bind().execute(
        sa.select(subs.c.assignment_id, subs.c.student_id, subs.c.student_question, subs.c.teacher_reply,
                  assignments.c.class_id, assignments.c.song_id, classes.c.teacher_id)
        .join(assignments, assignments.c.id == subs.c.assignment_id).join(classes, classes.c.id == assignments.c.class_id)
        .where(subs.c.student_question.isnot(None))).fetchall()
    now = datetime.now(timezone.utc)
    new_doubts, new_messages = [], []
    for row in rows:
        doubt_id = uuid.uuid4()
        new_doubts.append({"id": doubt_id, "class_id": row.class_id, "student_id": row.student_id,
                           "assignment_id": row.assignment_id, "song_id": row.song_id, "bar": None,
                           "status": "answered" if row.teacher_reply else "open", "created_at": now, "updated_at": now})
        new_messages.append({"id": uuid.uuid4(), "doubt_id": doubt_id, "author_id": row.student_id,
                             "body": row.student_question, "created_at": now})
        if row.teacher_reply:
            new_messages.append({"id": uuid.uuid4(), "doubt_id": doubt_id, "author_id": row.teacher_id,
                                 "body": row.teacher_reply, "created_at": now})
    if new_doubts:
        op.bulk_insert(doubts, new_doubts)
        op.bulk_insert(messages, new_messages)


def downgrade():
    op.drop_table("doubt_messages")
    op.drop_table("doubts")
