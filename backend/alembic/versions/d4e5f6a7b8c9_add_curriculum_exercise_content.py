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
    op.create_table(
        "course_attempts",
        sa.Column("id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("user_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("lesson_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("exercise_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("item_key", sa.String(length=120), nullable=False),
        sa.Column("exercise_type", sa.String(length=50), nullable=False),
        sa.Column("input_source", sa.String(length=20), nullable=False),
        sa.Column("expected_answer", sa.String(length=120), nullable=False),
        sa.Column("given_answer", sa.String(length=120), nullable=True),
        sa.Column("actual_notes", app.models.json_type.ConditionalJSON(), nullable=True),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("response_time_ms", sa.Integer(), nullable=True),
        sa.Column("hints_used", sa.Integer(), nullable=False),
        sa.Column("replays_used", sa.Integer(), nullable=False),
        sa.Column("error_type", sa.String(length=40), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["lesson_id"], ["curriculum_lessons.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["exercise_id"], ["curriculum_exercises.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("user_id", "lesson_id", "exercise_id", "item_key", "created_at"):
        op.create_index(f"ix_course_attempts_{column}", "course_attempts", [column], unique=False)
    op.create_table(
        "course_learner_items",
        sa.Column("id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("user_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("item_key", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("mastery", sa.Float(), nullable=False),
        sa.Column("box", sa.Integer(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("correct_count", sa.Integer(), nullable=False),
        sa.Column("incorrect_count", sa.Integer(), nullable=False),
        sa.Column("slow_count", sa.Integer(), nullable=False),
        sa.Column("hint_count", sa.Integer(), nullable=False),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "item_key", name="uq_course_learner_item"),
    )
    op.create_index("ix_course_learner_items_user_id", "course_learner_items", ["user_id"], unique=False)
    op.create_index("ix_course_learner_items_due_at", "course_learner_items", ["due_at"], unique=False)
    op.create_table(
        "course_confusion_pairs",
        sa.Column("id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("user_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("expected_item", sa.String(length=120), nullable=False),
        sa.Column("answered_item", sa.String(length=120), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "expected_item", "answered_item", name="uq_course_confusion_pair"),
    )
    op.create_index("ix_course_confusion_pairs_user_id", "course_confusion_pairs", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_course_confusion_pairs_user_id", table_name="course_confusion_pairs")
    op.drop_table("course_confusion_pairs")
    op.drop_index("ix_course_learner_items_due_at", table_name="course_learner_items")
    op.drop_index("ix_course_learner_items_user_id", table_name="course_learner_items")
    op.drop_table("course_learner_items")
    for column in ("created_at", "item_key", "exercise_id", "lesson_id", "user_id"):
        op.drop_index(f"ix_course_attempts_{column}", table_name="course_attempts")
    op.drop_table("course_attempts")
    op.drop_column("curriculum_exercises", "content")
