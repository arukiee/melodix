import pytest
from fastapi.testclient import TestClient
from app.factory import create_app
from app.models.user import User
from app.models.discovery import Classroom
from app.core.database import SessionLocal

def test_teacher_endpoints():
    app = create_app()
    client = TestClient(app)

    db = SessionLocal()
    # Login as teacher
    teacher = db.query(User).filter(User.email == "teacher@melodix.app").first()
    assert teacher is not None, "Teacher user must exist"

    login_res = client.post("/auth/login", data={"username": teacher.email, "password": "teacher123"})
    assert login_res.status_code == 200, login_res.text
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Test dashboard
    dash_res = client.get("/teacher/dashboard", headers=headers)
    assert dash_res.status_code == 200
    dash_data = dash_res.json()
    assert "total_students" in dash_data
    assert "avg_accuracy" in dash_data
    assert "students" in dash_data

    # Test students list
    students_res = client.get("/teacher/students", headers=headers)
    assert students_res.status_code == 200
    assert isinstance(students_res.json(), list)

    # Test classes list
    classes_res = client.get("/teacher/classes", headers=headers)
    assert classes_res.status_code == 200
    assert len(classes_res.json()) >= 1

    # Test assignments list
    assignments_res = client.get("/teacher/assignments", headers=headers)
    assert assignments_res.status_code == 200
    assert isinstance(assignments_res.json(), list)

    db.close()
