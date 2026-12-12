from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.factory import create_app
from app.models.song import Song
from app.models.user import User


client = TestClient(create_app())


def auth(db: Session, email: str) -> dict[str, str]:
    user = db.query(User).filter(User.email == email).one()
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}


def test_dashboard_classroom_assignment_submission_and_progress_flow():
    db = SessionLocal()
    try:
        teacher = auth(db, "teacher@melodix.app")
        student = auth(db, "student5@melodix.app")
        student_user = db.query(User).filter(User.email == "student5@melodix.app").one()
        song = db.query(Song).first()

        created = client.post(
            "/teacher/classes",
            json={"name": "Dashboard Flow Class", "level": "Beginner"},
            headers=teacher,
        )
        assert created.status_code == 201
        class_data = created.json()
        assert class_data["join_code"]

        joined = client.post(
            "/students/me/classes/join",
            json={"join_code": class_data["join_code"]},
            headers=student,
        )
        assert joined.status_code == 200

        added = client.post(
            f"/teacher/classes/{class_data['id']}/students",
            json={"email_or_username": "student6@melodix.app"},
            headers=teacher,
        )
        assert added.status_code == 200
        detail = client.get(f"/teacher/classes/{class_data['id']}", headers=teacher)
        assert detail.status_code == 200
        assert {member["email"] for member in detail.json()["members"]} >= {
            "student5@melodix.app",
            "student6@melodix.app",
        }

        removed = client.delete(
            f"/teacher/classes/{class_data['id']}/students/{student_user.id}",
            headers=teacher,
        )
        assert removed.status_code == 204
        detail = client.get(f"/teacher/classes/{class_data['id']}", headers=teacher)
        assert "student5@melodix.app" not in {
            member["email"] for member in detail.json()["members"]
        }

        joined_again = client.post(
            "/students/me/classes/join",
            json={"join_code": class_data["join_code"]},
            headers=student,
        )
        assert joined_again.status_code == 200

        assignment = client.post(
            "/teacher/assignments",
            json={
                "target_class_id": class_data["id"],
                "song_id": str(song.id),
                "title": "Dashboard flow assignment",
                "target_phase": 1,
            },
            headers=teacher,
        )
        assert assignment.status_code == 201
        assignment_data = assignment.json()

        student_class = client.get(
            f"/students/me/classes/{class_data['id']}", headers=student
        )
        assert student_class.status_code == 200
        assert student_class.json()["teacher"]["name"] == "Teacher"
        assert "Dashboard flow assignment" in {
            item["title"] for item in student_class.json()["assignments"]
        }

        session = client.post(
            "/students/me/sessions",
            json={
                "song_id": str(song.id),
                "phase": 1,
                "accuracy": 88,
                "duration_seconds": 120,
            },
            headers=student,
        )
        assert session.status_code == 201
        submitted = client.post(
            f"/students/me/assignments/{assignment_data['id']}/submit",
            json={"practice_session_id": session.json()["id"]},
            headers=student,
        )
        assert submitted.status_code == 200
        assert submitted.json()["status"] == "submitted"

        teacher_progress = client.get(
            f"/teacher/students/{student_user.id}", headers=teacher
        )
        assert teacher_progress.status_code == 200
        # One song session with no per-note results is under the 20-answer minimum, so no percentage is shown.
        assert teacher_progress.json()["stats"]["accuracy"] == "Not enough data yet"
    finally:
        db.close()


def test_dashboard_permissions():
    db = SessionLocal()
    try:
        student = auth(db, "student1@melodix.app")
        other_teacher = auth(db, "sarah.jenkins@melodix.app")
        teacher = auth(db, "teacher@melodix.app")

        assert client.get("/teacher/dashboard", headers=student).status_code == 403
        created = client.post(
            "/teacher/classes",
            json={"name": "Permission Flow Class"},
            headers=teacher,
        )
        assert created.status_code == 201
        assert client.get(
            f"/teacher/classes/{created.json()['id']}", headers=other_teacher
        ).status_code == 404
    finally:
        db.close()


def test_seeded_dev12345_classroom_is_visible_end_to_end():
    db = SessionLocal()
    try:
        teacher = auth(db, "teacher@melodix.app")
        student = auth(db, "student6@melodix.app")
        song = db.query(Song).first()
        classrooms = client.get("/teacher/classes", headers=teacher)
        assert classrooms.status_code == 200
        dev_class = next(item for item in classrooms.json() if item["join_code"] == "DEV12345")

        assert client.post(
            f"/teacher/classes/{dev_class['id']}/students",
            json={"email_or_username": "student6@melodix.app"},
            headers=teacher,
        ).status_code == 200
        assignment = client.post(
            "/teacher/assignments",
            json={
                "target_class_id": dev_class["id"],
                "song_id": str(song.id),
                "title": "DEV12345 dashboard work",
            },
            headers=teacher,
        )
        assert assignment.status_code == 201
        assert client.post(
            "/students/me/classes/join",
            json={"join_code": "DEV12345"},
            headers=student,
        ).status_code == 200
        detail = client.get(f"/students/me/classes/{dev_class['id']}", headers=student)
        assert detail.status_code == 200
        assert detail.json()["teacher"]["name"] == "Teacher"
        assert "DEV12345 dashboard work" in {
            item["title"] for item in detail.json()["assignments"]
        }
    finally:
        db.close()
