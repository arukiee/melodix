import os
import uuid
import pytest
import subprocess
import sys
import tempfile
from pathlib import Path


_database: Path | None = None


def pytest_configure(config):
    global _database
    _database = Path(tempfile.mkdtemp(prefix="melodix-tests-")) / "test.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{_database}"
    backend = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(backend))
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=backend,
        check=True,
        env=os.environ.copy(),
    )
    from app.core.database import SessionLocal
    from app.core.security import get_password_hash
    from app.models.discovery import (
        AssignmentSubmission,
        ClassMembership,
        Classroom,
        ClassSongAssignment,
    )
    from app.models.lesson import Lesson
    from app.models.song import Song
    from app.models.user import User

    db = SessionLocal()
    try:
        users = {}
        for email, name, role in (
            ("teacher@melodix.app", "Teacher", "TEACHER"),
            ("sarah.jenkins@melodix.app", "Sarah Jenkins", "TEACHER"),
            ("david.chen@melodix.app", "David Chen", "TEACHER"),
            ("admin@melodix.app", "Admin", "ADMIN"),
            ("student1@melodix.app", "Student One", "STUDENT"),
            ("student1@example.com", "Student One", "STUDENT"),
            ("student5@melodix.app", "Student Five", "STUDENT"),
            ("student6@melodix.app", "Student Six", "STUDENT"),
        ):
            user = User(
                email=email,
                full_name=name,
                role=role,
                password_hash=get_password_hash("teacher123" if role == "TEACHER" else "student123"),
            )
            db.add(user)
            users[email] = user
        song = Song(title="Test Song", artist="Test Artist", difficulty="BEGINNER")
        db.add(song)
        db.flush()
        db.add(Lesson(
            teacher_id=users["sarah.jenkins@melodix.app"].id,
            title="Published Lesson",
            slug="published-lesson",
            category="Theory",
            difficulty="BEGINNER",
            is_published=True,
        ))
        classroom = Classroom(
            name="Beginner Piano Batch A",
            teacher_id=users["teacher@melodix.app"].id,
            join_code="BEG101",
            join_code_enabled=True,
        )
        second_class = Classroom(
            name="Intermediate Piano Batch",
            teacher_id=users["teacher@melodix.app"].id,
            join_code="INT101",
            join_code_enabled=True,
        )
        dev_class = Classroom(
            name="Dev Piano Class",
            teacher_id=users["teacher@melodix.app"].id,
            join_code="DEV12345",
            join_code_enabled=True,
        )
        db.add_all((classroom, second_class, dev_class))
        db.flush()
        db.add_all((
            ClassMembership(class_id=classroom.id, user_id=users["student1@melodix.app"].id),
            ClassMembership(class_id=second_class.id, user_id=users["student5@melodix.app"].id),
        ))
        assignment = ClassSongAssignment(
            class_id=classroom.id,
            song_id=song.id,
            assigned_by=users["teacher@melodix.app"].id,
            target_phase=1,
        )
        db.add(assignment)
        db.flush()
        db.add(AssignmentSubmission(
            assignment_id=assignment.id,
            student_id=users["student1@melodix.app"].id,
            status="not_started",
        ))
        db.commit()
    finally:
        db.close()


@pytest.fixture
def ode_attempt():
    from app.core.database import SessionLocal
    from app.db.seed_notes import seed_transcriptions_and_notes
    from app.models.song import Song

    with SessionLocal() as db:
        seed_transcriptions_and_notes(db)
        song_id = str(db.query(Song).filter_by(title="Ode to Joy").one().id)

    def attempt(client, headers, full_speed=False):
        lesson = client.get(f"/api/v1/practice/songs/{song_id}", headers=headers).json()
        mission = next(m for level in lesson["levels"] for m in level["missions"]
                       if m["handMode"] == "right" and (not full_speed or m["bpm"] == 120))
        return dict(song_id=song_id, attempt_id=str(uuid.uuid4()), mission_id=mission["id"],
                    segment_id=mission["id"], student_notes=[
                        {"note": e["note"], "onset": e["relative_time"]} for e in mission["expectedEvents"]
                    ])
    return song_id, attempt
