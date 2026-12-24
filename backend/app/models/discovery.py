import uuid
from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Float, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.json_type import ConditionalUUID


class SavedSong(Base):
    __tablename__ = "saved_songs"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    user_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    song_id = Column(ConditionalUUID, ForeignKey("songs.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (UniqueConstraint("user_id", "song_id", name="uq_saved_song_user"),)

    user = relationship("User", foreign_keys=[user_id])
    song = relationship("Song", foreign_keys=[song_id])


class SongLearningProgress(Base):
    __tablename__ = "song_learning_progress"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    user_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    song_id = Column(ConditionalUUID, ForeignKey("songs.id", ondelete="CASCADE"), nullable=False, index=True)

    # Per-phase rolling average accuracy (last N sessions, capped 100)
    phase1_accuracy = Column(Float, default=0.0)
    phase2_accuracy = Column(Float, default=0.0)
    phase3_accuracy = Column(Float, default=0.0)

    # Sticky mastered-at timestamps: once set, a later bad session doesn't erase them
    phase1_mastered_at = Column(DateTime(timezone=True), nullable=True)
    phase2_mastered_at = Column(DateTime(timezone=True), nullable=True)
    phase3_mastered_at = Column(DateTime(timezone=True), nullable=True)

    # Song-level mastered = all 3 phases mastered
    mastered = Column(Boolean, default=False)
    mastered_at = Column(DateTime(timezone=True), nullable=True)

    # Legacy columns kept for backward compat during migration
    arrangement = Column(String(20), default="Easy")
    progress_percentage = Column(Float, default=0.0)
    completed = Column(Boolean, default=False)

    last_played_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (UniqueConstraint("user_id", "song_id", name="uq_song_learning_user"),)

    user = relationship("User", foreign_keys=[user_id])
    song = relationship("Song", foreign_keys=[song_id])


class Classroom(Base):
    __tablename__ = "classrooms"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    level = Column(String(50), nullable=True)
    join_code = Column(String(12), unique=True, index=True, nullable=True)
    join_code_enabled = Column(Boolean, default=True)
    is_archived = Column(Boolean, default=False, nullable=False, index=True)
    archived_at = Column(DateTime(timezone=True), nullable=True)
    teacher_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    teacher = relationship("User", foreign_keys=[teacher_id])
    memberships = relationship("ClassMembership", back_populates="classroom", cascade="all, delete-orphan")
    assignments = relationship("ClassSongAssignment", back_populates="classroom", cascade="all, delete-orphan")


class ClassMembership(Base):
    __tablename__ = "class_memberships"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    class_id = Column(ConditionalUUID, ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(20), default="active")
    joined_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (UniqueConstraint("class_id", "user_id", name="uq_class_member"),)

    classroom = relationship("Classroom", back_populates="memberships")
    user = relationship("User", foreign_keys=[user_id])


class ClassSongAssignment(Base):
    """Assignment: a teacher assigns a song+phase to a class with optional targets."""
    __tablename__ = "class_song_assignments"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    class_id = Column(ConditionalUUID, ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False, index=True)
    song_id = Column(ConditionalUUID, ForeignKey("songs.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_by = Column(ConditionalUUID, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    title = Column(String(255), nullable=True)  # optional override; defaults to song title
    instructions = Column(Text, nullable=True)
    target_student_id = Column(ConditionalUUID, nullable=True)
    target_phase = Column(Integer, nullable=True)  # which phase student must reach (1/2/3)
    target_accuracy = Column(Float, nullable=True)  # override mastery threshold per assignment
    due_date = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)

    classroom = relationship("Classroom", back_populates="assignments")
    song = relationship("Song", foreign_keys=[song_id])
    submissions = relationship("AssignmentSubmission", back_populates="assignment", cascade="all, delete-orphan")


class AssignmentSubmission(Base):
    """A student's submission/progress on an assignment, linked to their practice sessions."""
    __tablename__ = "assignment_submissions"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    assignment_id = Column(ConditionalUUID, ForeignKey("class_song_assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    status = Column(String(20), default="not_started")  # not_started, submitted, graded
    best_accuracy = Column(Float, nullable=True)
    best_phase = Column(Integer, nullable=True)
    practice_session_id = Column(
        ConditionalUUID,
        ForeignKey("practice_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    student_question = Column(Text)
    teacher_reply = Column(Text)
    teacher_grade = Column(String(10), nullable=True)  # e.g. A, B, C or numeric
    teacher_feedback = Column(Text, nullable=True)
    audio_object_name = Column(String(512), nullable=True)
    audio_content_type = Column(String(100), nullable=True)
    audio_sha256 = Column(String(64), nullable=True)

    submitted_at = Column(DateTime(timezone=True), nullable=True)
    graded_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (UniqueConstraint("assignment_id", "student_id", name="uq_submission_student"),)

    assignment = relationship("ClassSongAssignment", back_populates="submissions")
    student = relationship("User", foreign_keys=[student_id])
    practice_session = relationship("PracticeSession", foreign_keys=[practice_session_id])


class Doubt(Base):
    """A student's question to the teacher of one class, optionally about an assignment or a bar of a song."""
    __tablename__ = "doubts"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    class_id = Column(ConditionalUUID, ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    assignment_id = Column(ConditionalUUID, ForeignKey("class_song_assignments.id", ondelete="SET NULL"), nullable=True)
    song_id = Column(ConditionalUUID, ForeignKey("songs.id", ondelete="SET NULL"), nullable=True)
    bar = Column(Integer, nullable=True)
    status = Column(String(20), nullable=False, default="open")  # open (waiting for the teacher) or answered
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True)

    classroom = relationship("Classroom")
    student = relationship("User", foreign_keys=[student_id])
    assignment = relationship("ClassSongAssignment")
    messages = relationship("DoubtMessage", order_by="DoubtMessage.created_at", cascade="all, delete-orphan")


class DoubtMessage(Base):
    __tablename__ = "doubt_messages"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    doubt_id = Column(ConditionalUUID, ForeignKey("doubts.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    body = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    author = relationship("User")
