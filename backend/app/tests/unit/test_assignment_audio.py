import asyncio
import io
import uuid

import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.datastructures import Headers

import app.models
from app.api import student_classroom, teacher
from app.core.database import Base
from app.models.discovery import AssignmentSubmission, ClassMembership, Classroom, ClassSongAssignment
from app.models.practice_session import PracticeSession
from app.models.song import Song
from app.models.user import User


class MemoryStorage:
    def __init__(self):
        self.objects = {}

    def upload_bytes(self, object_name, data, content_type):
        self.objects[object_name] = (data, content_type)

    def download_bytes(self, object_name):
        return self.objects.get(object_name, (None, None))[0]

    def delete(self, object_name):
        self.objects.pop(object_name, None)


def make_assignment_db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    teacher_user = User(id=uuid.uuid4(), email="teacher@example.test", full_name="Teacher", role="TEACHER")
    student = User(id=uuid.uuid4(), email="student@example.test", full_name="Student", role="STUDENT")
    song = Song(id=uuid.uuid4(), title="Practice Song")
    classroom = Classroom(id=uuid.uuid4(), name="Piano Class", teacher_id=teacher_user.id)
    membership = ClassMembership(class_id=classroom.id, user_id=student.id, status="active")
    assignment = ClassSongAssignment(
        id=uuid.uuid4(), class_id=classroom.id, song_id=song.id, target_phase=1,
    )
    session = PracticeSession(
        id=uuid.uuid4(), user_id=student.id, song_id=song.id, phase=1,
        accuracy=91.0, duration_seconds=42,
    )
    db.add_all([teacher_user, student, song, classroom, membership, assignment, session])
    db.commit()
    return db, teacher_user, student, assignment, session


def test_assigned_performance_audio_is_saved_and_teacher_only(monkeypatch):
    db, teacher_user, student, assignment, session = make_assignment_db()
    storage = MemoryStorage()
    monkeypatch.setattr(student_classroom, "minio_service", storage)
    monkeypatch.setattr(teacher, "minio_service", storage)
    upload = UploadFile(
        filename="performance.webm",
        file=io.BytesIO(b"\x1a\x45\xdf\xa3recorded audio"),
        headers=Headers({"content-type": "audio/webm;codecs=opus"}),
    )

    submitted = asyncio.run(student_classroom.submit_assignment_with_audio(
        assignment.id, session.id, upload, db, student,
    ))
    submission = db.query(AssignmentSubmission).filter_by(assignment_id=assignment.id).one()
    assert submitted.status == "submitted"
    assert submission.audio_content_type == "audio/webm"
    assert submission.audio_object_name in storage.objects

    response = teacher.get_submission_audio(submission.id, db, teacher_user)
    assert response.body == b"\x1a\x45\xdf\xa3recorded audio"
    assert response.media_type == "audio/webm"
    assert teacher.list_submissions(assignment.id, db, teacher_user)[0].has_audio is True

    another_teacher = User(id=uuid.uuid4(), email="other@example.test", full_name="Other", role="TEACHER")
    db.add(another_teacher)
    db.commit()
    with pytest.raises(HTTPException) as error:
        teacher.get_submission_audio(submission.id, db, another_teacher)
    assert error.value.status_code == 404
    db.close()


def test_assignment_audio_rejects_non_audio_upload(monkeypatch):
    db, _, student, assignment, session = make_assignment_db()
    monkeypatch.setattr(student_classroom, "minio_service", MemoryStorage())
    upload = UploadFile(
        filename="notes.txt",
        file=io.BytesIO(b"not audio"),
        headers=Headers({"content-type": "text/plain"}),
    )

    with pytest.raises(HTTPException) as error:
        asyncio.run(student_classroom.submit_assignment_with_audio(
            assignment.id, session.id, upload, db, student,
        ))
    assert error.value.status_code == 415
    db.close()


def test_assignment_audio_rejects_mismatched_file_signature(monkeypatch):
    db, _, student, assignment, session = make_assignment_db()
    monkeypatch.setattr(student_classroom, "minio_service", MemoryStorage())
    upload = UploadFile(
        filename="performance.webm",
        file=io.BytesIO(b"not a webm recording"),
        headers=Headers({"content-type": "audio/webm"}),
    )

    with pytest.raises(HTTPException) as error:
        asyncio.run(student_classroom.submit_assignment_with_audio(
            assignment.id, session.id, upload, db, student,
        ))
    assert error.value.status_code == 415
    db.close()
