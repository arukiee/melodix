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
from app.models.student_progress import StudentLearningState
from app.models.song import Song
from app.models.user import User


class MemoryStorage:
    def __init__(self):
        self.objects = {}

    def upload_bytes(self, object_name, data, content_type):
        self.objects[object_name] = (data, content_type)

    def download(self, object_name):
        return self.objects[object_name][0]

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
    state = StudentLearningState(user_id=student.id, performance_history={
        str(song.id): {"EASY": [{"session_id": str(session.id), "assignment_id": str(assignment.id)}]}
    })
    db.add_all([teacher_user, student, song, classroom, membership, assignment, session, state])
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
    db.expire_all()
    assert submitted.status == "submitted"
    assert submission.audio_object_name not in submitted.model_dump_json()
    assert submission.audio_object_name not in teacher.list_submissions(assignment.id, db, teacher_user)[0].model_dump_json()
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
    assert response.headers["cache-control"] == "private, no-store"
    with pytest.raises(HTTPException, match="Assignment not found"):
        teacher.list_submissions(assignment.id, db, another_teacher)
    with pytest.raises(HTTPException, match="Submission not found"):
        teacher.grade_submission(submission.id, teacher.SubmissionGrade(teacher_grade="A"), db, another_teacher)
    assert submission.teacher_grade is None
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


def test_private_assignment_question_and_grading_are_scoped_to_the_recipient():
    db, owner, student, original, session = make_assignment_db()
    other = User(id=uuid.uuid4(), email="other@example.test", full_name="Other", role="STUDENT")
    db.add_all([other, ClassMembership(class_id=original.class_id, user_id=other.id, status="active")])
    db.commit()
    assignment = teacher.create_assignment(teacher.CreateAssignmentPayload(
        target_class_id=str(original.class_id), song_id=str(original.song_id), target_student_id=student.id,
    ), db, owner)
    aid = uuid.UUID(assignment.id)
    assert [a.id for a in student_classroom.list_student_assignments(db, other)] == [str(original.id)]
    question = student_classroom.AssignmentQuestion(question="Which key is D?")
    with pytest.raises(HTTPException, match="Assignment not found"):
        student_classroom.ask_question(aid, question, db, other)
    with pytest.raises(HTTPException, match="Assignment not found"):
        student_classroom.submit_assignment(aid, student_classroom.SubmitAssignmentRequest(
            practice_session_id=session.id), db, other)
    student_classroom.ask_question(aid, question, db, student)
    student_classroom.ask_question(aid, student_classroom.AssignmentQuestion(question="And E?"), db, student)
    from app.api import doubts
    inbox = doubts.teacher_doubts("open", db, owner)
    assert sorted(d.messages[0].body for d in inbox) == ["And E?", "Which key is D?"]
    assert inbox[0].assignment_id == str(aid)
    first = next(d for d in inbox if d.messages[0].body == "Which key is D?")
    answered = doubts.reply(uuid.UUID(first.id), doubts.MessageIn(body="Between the two black keys."), db, owner)
    assert answered.status == "answered" and answered.messages[-1].from_teacher
    assert {d.status for d in doubts.my_doubts(None, db, student)} == {"open", "answered"}
    assert doubts.my_doubts(None, db, other) == [] and doubts.teacher_doubts(None, db, User(id=uuid.uuid4())) == []
    with pytest.raises(HTTPException, match="Question not found"):
        doubts.follow_up(uuid.UUID(first.id), doubts.MessageIn(body="hi"), db, other)
    assert doubts.follow_up(uuid.UUID(first.id), doubts.MessageIn(body="Thanks!"), db, student).status == "open"
    grade = teacher.SubmissionGrade(teacher_grade="A")
    with pytest.raises(HTTPException, match="Play this assignment"):
        student_classroom.submit_assignment(aid, student_classroom.SubmitAssignmentRequest(
            practice_session_id=session.id), db, student)
    state = db.query(StudentLearningState).one()
    state.performance_history = {str(original.song_id): {"EASY": [
        {"session_id": str(session.id), "assignment_id": str(aid)}]}}
    db.commit()
    student_classroom.submit_assignment(aid, student_classroom.SubmitAssignmentRequest(
        practice_session_id=session.id), db, student)
    sub, = teacher.list_submissions(aid, db, owner)
    with pytest.raises(HTTPException, match="Submission not found"):
        teacher.grade_submission(uuid.UUID(sub.id), grade, db, other)
    teacher.grade_submission(uuid.UUID(sub.id), grade, db, owner)
    saved = next(a for a in student_classroom.list_student_assignments(db, student) if a.id == assignment.id)
    assert saved.teacher_grade == "A"
    with pytest.raises(HTTPException) as repeat:
        student_classroom.submit_assignment(aid, student_classroom.SubmitAssignmentRequest(
            practice_session_id=session.id), db, student)
    assert repeat.value.status_code == 409
    assert db.query(AssignmentSubmission).filter_by(assignment_id=aid).one().status == "graded"


def test_teacher_sees_coach_review_and_to_grade_count(monkeypatch):
    from app.models.practice_note_result import PracticeNoteResult
    db, teacher_user, student, assignment, session = make_assignment_db()
    db.add_all([PracticeNoteResult(practice_session_id=session.id, user_id=student.id, expected_pitch=62,
                                   played_pitch=62 if i else 64, result_type="correct" if i else "wrong_pitch")
                for i in range(4)])
    db.commit()
    student_classroom.submit_assignment(assignment.id, student_classroom.SubmitAssignmentRequest(
        practice_session_id=session.id), db, student)

    review = teacher.list_submissions(assignment.id, db, teacher_user)[0].coach_review
    assert review.startswith("You played 3 of 4 notes right (75%).") and "E4 where the song needs D4" in review
    monkeypatch.setattr(teacher, "_overview", lambda db, s: {"sort_key": 0, "struggling": False,
                                                             "summary": {"accuracy": {"percent": None}}})
    monkeypatch.setattr(teacher, "_student_item", lambda s, row: None)
    monkeypatch.setattr(teacher, "TeacherDashboardResponse", lambda **kw: kw)
    assert teacher.get_teacher_dashboard(db, teacher_user)["to_grade_count"] == 1
    submission = db.query(AssignmentSubmission).one()
    teacher.grade_submission(submission.id, teacher.SubmissionGrade(teacher_grade="8/10"), db, teacher_user)
    assert teacher.get_teacher_dashboard(db, teacher_user)["to_grade_count"] == 0


def test_failed_replacement_keeps_previous_recording(monkeypatch):
    db, owner, student, assignment, session = make_assignment_db()
    previous = AssignmentSubmission(assignment_id=assignment.id, student_id=student.id,
                                    status="submitted", audio_object_name="kept.webm")
    db.add(previous)
    db.commit()

    class Offline:
        def upload_bytes(self, *args):
            raise ConnectionError("internal host")

        def download(self, *args):
            raise ConnectionError("internal host")

    for storage in (None, Offline()):
        monkeypatch.setattr(student_classroom, "minio_service", storage)
        monkeypatch.setattr(teacher, "minio_service", storage)
        upload = UploadFile(filename="new.webm", file=io.BytesIO(b"\x1a\x45\xdf\xa3audio"),
                            headers=Headers({"content-type": "audio/webm"}))
        with pytest.raises(HTTPException) as failed:
            asyncio.run(student_classroom.submit_assignment_with_audio(assignment.id, session.id, upload, db, student))
        assert failed.value.status_code == 503 and "internal host" not in failed.value.detail
        db.rollback()
        assert previous.audio_object_name == "kept.webm"
        with pytest.raises(HTTPException) as unavailable:
            teacher.get_submission_audio(previous.id, db, owner)
        assert unavailable.value.status_code == 503 and "internal host" not in unavailable.value.detail
    db.close()
