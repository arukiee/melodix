import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.api.student_progress import _local_date, local_today, streak_from_dates
from app.core.database import SessionLocal
from app.factory import create_app
from app.models.user import User
from app.models.user_gamification import UserGamification


def _student(client):
    email = f"goal_{uuid.uuid4()}@example.com"
    assert client.post("/auth/register", json={"email": email, "full_name": "Goal Student", "password": "password123"}).status_code == 200
    token = client.post("/auth/login", data={"username": email, "password": "password123"}).json()["access_token"]
    return email, {"Authorization": f"Bearer {token}"}


def test_practice_time_accumulates_and_feeds_daily_goal():
    client = TestClient(create_app())
    email, headers = _student(client)

    for seconds in (60, 60, 30):
        res = client.post("/students/me/practice-time", headers=headers, json={"seconds": seconds, "tz_offset_minutes": 0})
        assert res.status_code == 200, res.text
    assert client.post("/students/me/practice-time", headers=headers, json={"seconds": 61}).status_code == 422
    assert client.post("/students/me/practice-time", headers=headers, json={"seconds": 0}).status_code == 422

    stats = client.get("/students/me/stats", headers=headers, params={"tz_offset_minutes": 0}).json()
    assert stats["practice_minutes_today"] == 2
    assert stats["daily_goal_minutes"] == 30

    assert client.patch("/users/profile", headers=headers, json={"daily_practice_goal": 45}).status_code == 200
    assert client.get("/students/me/stats", headers=headers).json()["daily_goal_minutes"] == 45


def test_counter_resets_on_a_new_local_day():
    client = TestClient(create_app())
    email, headers = _student(client)
    client.post("/students/me/practice-time", headers=headers, json={"seconds": 60})

    db = SessionLocal()
    user = db.query(User).filter_by(email=email).one()
    row = db.query(UserGamification).filter_by(user_id=user.id).one()
    row.practice_date = local_today(0) - timedelta(days=1)
    db.commit()
    db.close()

    assert client.get("/students/me/stats", headers=headers).json()["practice_minutes_today"] == 0
    client.post("/students/me/practice-time", headers=headers, json={"seconds": 60})
    assert client.get("/students/me/stats", headers=headers).json()["practice_minutes_today"] == 1


def test_streak_uses_local_dates():
    today = date(2026, 12, 12)
    assert streak_from_dates({today, today - timedelta(days=1), today - timedelta(days=2)}, today) == 3
    assert streak_from_dates({today - timedelta(days=1), today - timedelta(days=2)}, today) == 2
    assert streak_from_dates({today - timedelta(days=2)}, today) == 0
    # 03:00 UTC on the 13th is still the 12th in California (offset +480).
    late_evening = datetime(2026, 12, 13, 3, 0, tzinfo=timezone.utc)
    assert _local_date(late_evening, 480) == date(2026, 12, 12)
    assert _local_date(late_evening.replace(tzinfo=None), 0) == date(2026, 12, 13)
