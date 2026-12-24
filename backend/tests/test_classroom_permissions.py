from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.factory import create_app
from app.models.discovery import AssignmentSubmission, ClassMembership, Classroom
from app.models.user import User


client = TestClient(create_app())


def headers(db: Session, email: str) -> dict[str, str]:
    user = db.query(User).filter(User.email == email).one()
    return {"Authorization": f"Bearer {create_access_token(user.id, role=user.role)}"}


def test_roles_and_teacher_ownership():
    db = SessionLocal()
    try:
        student = headers(db, "student1@melodix.app")
        assert client.get("/teacher/dashboard", headers=student).status_code == 403
        assert client.patch("/users/me", json={"role": "ADMIN"}, headers=student).status_code == 403
        assert client.get("/users/me", headers=student).json()["role"] == "STUDENT"
        admin = headers(db, "admin@melodix.app")
        assert client.get("/students/me/classes", headers=admin).status_code == 403
        teacher = headers(db, "teacher@melodix.app")
        other = headers(db, "sarah.jenkins@melodix.app")
        created = client.post("/teacher/classes", json={"name": "Owned"}, headers=teacher)
        assert created.status_code == 201
        class_id = created.json()["id"]
        assert client.get(f"/teacher/classes/{class_id}", headers=other).status_code == 404
        assert client.delete(f"/teacher/classes/{class_id}", headers=other).status_code == 404
    finally:
        db.close()


def test_join_errors_are_generic_and_rate_limited():
    db = SessionLocal()
    try:
        # Exhaust only this student's join budget, independent of dashboard scenarios.
        db.add(User(email="join-limit@example.com", full_name="Join Limit", role="STUDENT"))
        db.commit()
        student = headers(db, "join-limit@example.com")
        invalid = client.post("/students/me/classes/join", json={"join_code": "nope"}, headers=student)
        disabled = db.query(Classroom).filter(Classroom.join_code == "INT101").one()
        disabled.join_code_enabled = False
        db.commit()
        disabled_response = client.post(
            "/students/me/classes/join", json={"join_code": "INT101"}, headers=student
        )
        archived = Classroom(
            name="Archived Class",
            teacher_id=db.query(User).filter(User.email == "teacher@melodix.app").one().id,
            join_code="ARC101",
            join_code_enabled=True,
            is_archived=True,
        )
        db.add(archived)
        db.commit()
        archived.is_archived = True
        db.commit()
        archived_response = client.post(
            "/students/me/classes/join", json={"join_code": " ARC101 "}, headers=student
        )
        assert invalid.status_code == disabled_response.status_code == archived_response.status_code == 400
        assert invalid.json()["detail"] == disabled_response.json()["detail"] == archived_response.json()["detail"]
        for _ in range(5):
            client.post("/students/me/classes/join", json={"join_code": "invalid"}, headers=student)
        limited = client.post("/students/me/classes/join", json={"join_code": "invalid"}, headers=student)
        assert limited.status_code == 429
    finally:
        db.close()


def test_removed_membership_loses_access_and_rejoining_reactivates_same_row():
    db = SessionLocal()
    try:
        classroom = db.query(Classroom).filter(Classroom.join_code == "BEG101").one()
        student = db.query(User).filter(User.email == "student1@melodix.app").one()
        membership = db.query(ClassMembership).filter_by(class_id=classroom.id, user_id=student.id).one()
        teacher = headers(db, "teacher@melodix.app")
        assert client.delete(f"/teacher/classes/{classroom.id}/students/{student.id}", headers=teacher).status_code == 204
        assert client.get(f"/students/me/classes/{classroom.id}", headers=headers(db, student.email)).status_code == 403
        response = client.post("/students/me/classes/join", json={"join_code": "BEG101"}, headers=headers(db, student.email))
        assert response.status_code == 200
        db.expire_all()
        assert db.query(ClassMembership).filter_by(id=membership.id).one().status == "active"
    finally:
        db.close()


def test_new_member_gets_not_started_submission_and_teacher_is_never_student():
    db = SessionLocal()
    try:
        student = headers(db, "student5@melodix.app")
        response = client.post(
            "/students/me/classes/join",
            json={"join_code": " BEG101 "},
            headers=student,
        )
        assert response.status_code == 200
        db.expire_all()
        student_id = db.query(User).filter(User.email == "student5@melodix.app").one().id
        teacher_id = db.query(User).filter(User.email == "teacher@melodix.app").one().id
        submissions = db.query(AssignmentSubmission).all()
        assert any(sub.student_id == student_id and sub.status == "not_started" for sub in submissions)
        assert all(sub.student_id != teacher_id for sub in submissions)
    finally:
        db.close()


def test_classmates_expose_only_public_fields():
    db = SessionLocal()
    try:
        classroom = db.query(Classroom).filter(Classroom.join_code == "BEG101").one()
        response = client.get(
            f"/students/me/classes/{classroom.id}",
            headers=headers(db, "student1@melodix.app"),
        )
        if response.status_code == 403:
            response = client.post(
                "/students/me/classes/join",
                json={"join_code": " BEG101 "},
                headers=headers(db, "student1@melodix.app"),
            )
            response = client.get(
                f"/students/me/classes/{classroom.id}",
                headers=headers(db, "student1@melodix.app"),
            )
        assert response.status_code == 200
        assert all(set(classmate) <= {"id", "name", "avatar_url"} for classmate in response.json()["classmates"])
    finally:
        db.close()


def test_archiving_keeps_submissions():
    db = SessionLocal()
    try:
        classroom = db.query(Classroom).filter(Classroom.join_code == "BEG101").one()
        submission = db.query(AssignmentSubmission).first()
        teacher = headers(db, "teacher@melodix.app")
        response = client.delete(f"/teacher/classes/{classroom.id}", headers=teacher)
        assert response.status_code == 204
        db.expire_all()
        assert db.query(AssignmentSubmission).filter_by(id=submission.id).one() is not None
    finally:
        db.close()
