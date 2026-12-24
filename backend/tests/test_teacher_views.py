import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.factory import create_app
from app.models.course_lesson import CourseLessonAttempt
from app.models.curriculum import CurriculumLesson
from app.models.discovery import ClassMembership, Classroom
from app.models.practice_day import PracticeDay
from app.models.profile import Profile
from app.models.user import User
from app.services.student_summary import local_today

client = TestClient(create_app())
UTC = timezone.utc


def _user(db, role, offset=None):
    user = User(email=f"{role.lower()}-{uuid.uuid4().hex[:10]}@example.com", full_name=f"{role.title()} Person", role=role)
    db.add(user)
    db.flush()
    db.add(Profile(user_id=user.id, tz_offset_minutes=offset))
    db.commit()
    return user


def _auth(user):
    return {"Authorization": f"Bearer {create_access_token(user.id, role=user.role)}"}


def _class(db, teacher, *students, status="active"):
    room = Classroom(name=f"Class {uuid.uuid4().hex[:6]}", teacher_id=teacher.id, join_code=uuid.uuid4().hex[:8].upper())
    db.add(room)
    db.flush()
    db.add_all([ClassMembership(class_id=room.id, user_id=s.id, status=status) for s in students])
    db.commit()
    return room


def _answers(db, student, count, correct, when=None):
    lesson = db.query(CurriculumLesson).first()
    when = when or datetime.now(UTC)
    db.add_all([CourseLessonAttempt(user_id=student.id, lesson_id=lesson.id if lesson else uuid.uuid4(), step="find",
                                    target_note="E4", played_note="E4" if index < correct else "F4",
                                    correct=index < correct, created_at=when) for index in range(count)])
    db.commit()


def _refused_without_leak(response, name, email):
    assert response.status_code in (403, 404)
    assert name not in response.text and email not in response.text


def test_teacher_cannot_see_another_teachers_student():
    db = SessionLocal()
    mine, other = _user(db, "TEACHER"), _user(db, "TEACHER")
    student = _user(db, "STUDENT")
    _class(db, other, student)
    _class(db, mine)
    _refused_without_leak(client.get(f"/teacher/students/{student.id}", headers=_auth(mine)), student.full_name, student.email)
    assert all(row["id"] != str(student.id) for row in client.get("/teacher/students", headers=_auth(mine)).json())
    assert client.get("/teacher/dashboard", headers=_auth(mine)).json()["students"] == []
    db.close()


def test_student_who_left_the_class_is_hidden():
    db = SessionLocal()
    teacher, student = _user(db, "TEACHER"), _user(db, "STUDENT")
    room = _class(db, teacher, student, status="removed")
    _refused_without_leak(client.get(f"/teacher/students/{student.id}", headers=_auth(teacher)), student.full_name, student.email)
    assert client.get("/teacher/students", headers=_auth(teacher)).json() == []
    assert client.get(f"/teacher/classes/{room.id}", headers=_auth(teacher)).json()["members"] == []
    db.close()


def test_student_account_cannot_call_teacher_endpoints():
    db = SessionLocal()
    teacher, student, classmate = _user(db, "TEACHER"), _user(db, "STUDENT"), _user(db, "STUDENT")
    room = _class(db, teacher, student, classmate)
    for path in ("/teacher/dashboard", "/teacher/students", f"/teacher/students/{classmate.id}", f"/teacher/classes/{room.id}"):
        _refused_without_leak(client.get(path, headers=_auth(student)), classmate.full_name, classmate.email)
    db.close()


def test_status_labels_course_only_never_active_and_inactive():
    db = SessionLocal()
    teacher = _user(db, "TEACHER")
    course_only, never, slowing, gone = (_user(db, "STUDENT") for _ in range(4))
    _class(db, teacher, course_only, never, slowing, gone)
    _answers(db, course_only, 3, 3)
    db.add(PracticeDay(user_id=never.id, local_date=local_today(0), seconds=900))  # app open, no answers
    db.commit()
    _answers(db, slowing, 1, 1, datetime.now(UTC) - timedelta(days=4))
    _answers(db, gone, 1, 1, datetime.now(UTC) - timedelta(days=10))

    rows = {row["id"]: row for row in client.get("/teacher/students", headers=_auth(teacher)).json()}
    assert rows[str(course_only.id)]["status"] == "Active" and rows[str(course_only.id)]["lastActive"] == "Today"
    assert rows[str(never.id)]["status"] == "Not started" and rows[str(never.id)]["lastActive"] == "Never"
    assert rows[str(slowing.id)]["status"] == "Slowing down"
    assert rows[str(gone.id)]["status"] == "Inactive"
    order = [row["id"] for row in client.get("/teacher/students", headers=_auth(teacher)).json()]
    assert order == [str(gone.id), str(slowing.id), str(never.id), str(course_only.id)]  # stopped practising first
    db.close()


def test_teacher_view_uses_the_students_stored_offset_with_utc_fallback(monkeypatch):
    from app.api import teacher as teacher_api
    seen = []
    real = teacher_api.student_summary
    monkeypatch.setattr(teacher_api, "student_summary", lambda db, uid, offset: seen.append((uid, offset)) or real(db, uid, offset))
    db = SessionLocal()
    teacher = _user(db, "TEACHER", offset=-330)
    abroad, unknown = _user(db, "STUDENT", offset=600), _user(db, "STUDENT", offset=None)
    _class(db, teacher, abroad, unknown)
    client.get("/teacher/students", headers=_auth(teacher))
    assert dict(seen) == {abroad.id: 600, unknown.id: 0}  # never the teacher's own -330
    db.close()


def test_accuracy_is_not_enough_data_below_twenty_answers_and_never_zero():
    db = SessionLocal()
    teacher, student = _user(db, "TEACHER"), _user(db, "STUDENT")
    _class(db, teacher, student)
    _answers(db, student, 19, 2)  # 11% on 19 answers: still no percentage and no struggling flag
    detail = client.get(f"/teacher/students/{student.id}", headers=_auth(teacher)).json()
    assert detail["accuracyPercent"] is None and detail["accuracyAnswers"] == 19
    assert detail["stats"]["accuracy"] == "Not enough data yet" and detail["struggling"] is False
    assert detail["averageResponseMs"] is None
    assert all(answer["response_time_ms"] is None for answer in detail["recentAnswers"])  # shown as "not recorded"

    _answers(db, student, 1, 0)
    detail = client.get(f"/teacher/students/{student.id}", headers=_auth(teacher)).json()
    assert detail["accuracyPercent"] == 10 and detail["struggling"] is True
    assert detail["weakNotes"] == ["E4"]
    row = client.get("/teacher/students", headers=_auth(teacher)).json()[0]
    assert row["accuracy"] == "10%" and row["struggling"] is True and row["weakNotes"] == ["E4"]
    db.close()


def test_detail_shows_real_level_and_honest_upcoming():
    db = SessionLocal()
    teacher, student = _user(db, "TEACHER"), _user(db, "STUDENT")
    _class(db, teacher, student)
    detail = client.get(f"/teacher/students/{student.id}", headers=_auth(teacher)).json()
    assert detail["level"] == "Level 1 Beginner" and detail["lessonsCompleted"] == 0 and detail["totalXp"] == 0
    assert detail["upcomingAssignments"] == []
    assert detail["status"] == "Not started" and detail["lastActive"] == "Never"
    db.close()


def test_submissions_from_a_student_who_left_are_hidden():
    from app.models.discovery import AssignmentSubmission, ClassSongAssignment
    db = SessionLocal()
    teacher, stays, left = _user(db, "TEACHER"), _user(db, "STUDENT"), _user(db, "STUDENT")
    room = _class(db, teacher, stays)
    db.add(ClassMembership(class_id=room.id, user_id=left.id, status="removed"))
    assignment = ClassSongAssignment(class_id=room.id, song_id=uuid.uuid4(), title="Scales")
    db.add(assignment)
    db.flush()
    gone = AssignmentSubmission(assignment_id=assignment.id, student_id=left.id, status="submitted")
    db.add_all([AssignmentSubmission(assignment_id=assignment.id, student_id=stays.id, status="submitted"), gone])
    db.commit()
    subs = client.get(f"/teacher/assignments/{assignment.id}/submissions", headers=_auth(teacher)).json()
    assert [s["student_id"] for s in subs] == [str(stays.id)]
    graded = client.patch(f"/teacher/submissions/{gone.id}", json={"teacher_grade": "A"}, headers=_auth(teacher))
    _refused_without_leak(graded, left.full_name, left.email)
    db.close()


def test_shared_student_does_not_grant_access_to_another_class_submission(monkeypatch):
    from unittest.mock import Mock
    from app.api import teacher
    from app.models.discovery import AssignmentSubmission, ClassSongAssignment

    storage = Mock()
    storage.download.return_value = b"private recording"
    monkeypatch.setattr(teacher, "minio_service", storage)
    with SessionLocal() as db:
        owner, other = _user(db, "TEACHER"), _user(db, "TEACHER")
        student, peer = _user(db, "STUDENT"), _user(db, "STUDENT")
        room = _class(db, owner, student, peer)
        _class(db, other, student)
        assignment = ClassSongAssignment(class_id=room.id, song_id=uuid.uuid4(), title="Scales")
        db.add(assignment)
        db.flush()
        sub = AssignmentSubmission(assignment_id=assignment.id, student_id=student.id, status="submitted",
                                   audio_object_name="private.webm")
        db.add(sub)
        db.commit()
        path = f"/teacher/submissions/{sub.id}"
        listing = f"/teacher/assignments/{assignment.id}/submissions"
        for actor in (other, student, peer):
            headers = _auth(actor)
            for response in (client.get(listing, headers=headers), client.get(path + "/audio", headers=headers),
                             client.patch(path, headers=headers, json={"teacher_grade": "F"})):
                _refused_without_leak(response, student.full_name, student.email)
                assert b"private recording" not in response.content
        storage.download.assert_not_called()
        db.refresh(sub)
        assert sub.teacher_grade is None
        audio = client.get(path + "/audio", headers=_auth(owner))
        assert audio.content == b"private recording"
        assert audio.headers["cache-control"] == "private, no-store"
        from hashlib import sha256
        sub.audio_sha256 = sha256(audio.content).hexdigest()
        db.commit()
        assert client.get(path + "/audio", headers=_auth(owner)).content == audio.content
        storage.download.return_value = b"corrupted"
        damaged = client.get(path + "/audio", headers=_auth(owner))
        assert damaged.status_code == 503 and b"corrupted" not in damaged.content
        storage.download.side_effect = FileNotFoundError()
        assert client.get(path + "/audio", headers=_auth(owner)).status_code == 404
        assert client.patch(path, headers=_auth(owner), json={"teacher_grade": "A"}).is_success
