import os
import sqlite3
import subprocess
import sys
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.factory import create_app
from app.models.practice_day import PracticeDay
from app.models.user import User
from app.services.practice_time import MAX_SESSION_SECONDS, add_practice_seconds, clock_cutover, seconds_by_day_from_sessions, seconds_on

BACKEND = Path(__file__).resolve().parents[1]
UTC = timezone.utc


def test_backfill_merges_overlaps_splits_midnight_and_skips_bad_rows():
    sessions = [
        ("u1", datetime(2026, 12, 1, 10, 10, tzinfo=UTC), 600),   # 10:00-10:10
        ("u1", datetime(2026, 12, 1, 10, 15, tzinfo=UTC), 600),   # 10:05-10:15, overlaps 5 min
        ("u1", datetime(2026, 12, 2, 0, 5), 600),                 # naive UTC, 23:55-00:05 across midnight
        ("u1", datetime(2026, 12, 3, 9, 0, tzinfo=UTC), 0),       # zero: skipped
        ("u1", datetime(2026, 12, 3, 9, 0, tzinfo=UTC), None),    # missing: skipped
        ("u1", datetime(2026, 12, 3, 9, 0, tzinfo=UTC), MAX_SESSION_SECONDS + 1),  # implausible: skipped
        ("u2", datetime(2026, 12, 4, 9, 0, tzinfo=UTC), 120),     # saved after the clock started
    ]
    by_day, counts = seconds_by_day_from_sessions(sessions, cutover=clock_cutover(date(2026, 12, 4)))
    assert by_day == {("u1", date(2026, 12, 1)): 900 + 300, ("u1", date(2026, 12, 2)): 300}
    assert counts == {"sessions": 7, "skipped_missing_or_zero": 2, "skipped_too_long": 1,
                      "skipped_after_cutover": 1, "overlap_seconds_removed": 300}


def test_clock_cutover_is_earliest_utc_instant_of_that_local_day():
    assert clock_cutover(None) is None
    assert clock_cutover(date(2026, 12, 13)) == datetime(2026, 12, 12, 10, 0, tzinfo=UTC)


def test_no_sessions_backfills_nothing():
    by_day, counts = seconds_by_day_from_sessions([])
    assert by_day == {} and counts["sessions"] == 0


def test_add_practice_seconds_increments_one_row_per_day():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(email="clock@example.com", full_name="Clock", role="STUDENT")
    db.add(user)
    db.commit()
    day = date(2026, 12, 13)
    for seconds in (10, 10, 5):
        add_practice_seconds(db, user.id, day, seconds)
    add_practice_seconds(db, user.id, date(2026, 12, 14), 7)
    db.commit()
    assert seconds_on(db, user.id, day) == 25
    assert seconds_on(db, user.id, date(2026, 12, 14)) == 7
    assert seconds_on(db, user.id, date(2026, 12, 12)) == 0
    assert db.query(PracticeDay).count() == 2


def test_daily_goal_and_total_read_practice_days():
    client = TestClient(create_app())
    email = f"days_{uuid.uuid4()}@example.com"
    client.post("/auth/register", json={"email": email, "full_name": "Days", "password": "password123"})
    token = client.post("/auth/login", data={"username": email, "password": "password123"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    for _ in range(3):
        assert client.post("/students/me/practice-time", headers=headers, json={"seconds": 40}).status_code == 200
    stats = client.get("/students/me/stats", headers=headers).json()
    assert stats["practice_minutes_today"] == 2
    assert stats["total_practice_minutes"] == 2  # same source, so the two numbers can't disagree


def _alembic(database, *args):
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{database}"
    return subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, env=env,
                          check=True, capture_output=True, text=True)


def test_migration_carries_today_backfills_history_and_downgrades(tmp_path):
    database = tmp_path / "practice_days.db"
    _alembic(database, "upgrade", "j1c2d3e4f5a6")
    with sqlite3.connect(database) as conn:
        conn.execute("INSERT INTO users (id,email,full_name,role,is_active) VALUES ('s1','s1@example.com','S1','STUDENT',1)")
        conn.execute("INSERT INTO user_stats (user_id,xp,streak_days,hearts_updated_at,quests,practice_seconds_today,practice_date) "
                     "VALUES ('s1',0,1,'2026-12-13 00:00:00','[]',90,'2026-12-13')")
        for sid, created, seconds in (("p1", "2026-12-10 10:10:00", 600), ("p2", "2026-12-10 10:15:00", 600),
                                      ("p3", "2026-12-11 09:00:00", 0), ("p4", "2026-12-13 09:00:00", 300)):
            conn.execute("INSERT INTO practice_sessions (id,user_id,song_id,phase,accuracy,duration_seconds,xp_earned,created_at) "
                         f"VALUES ('{sid}','s1','song',1,80,{seconds},0,'{created}')")
        conn.commit()

    result = _alembic(database, "upgrade", "k2d3e4f5a6b7")
    assert "'skipped_missing_or_zero': 1" in result.stderr and "'skipped_after_cutover': 1" in result.stderr
    with sqlite3.connect(database) as conn:
        days = conn.execute("SELECT local_date, seconds FROM practice_days ORDER BY local_date").fetchall()
        # 12-10: overlapping sessions count once (15 min); 12-13: only the live clock's 90 s, the session is after cutover.
        assert days == [("2026-12-10", 900), ("2026-12-13", 90)]
        assert "practice_seconds_today" not in {row[1] for row in conn.execute("PRAGMA table_info(user_stats)")}

    _alembic(database, "downgrade", "j1c2d3e4f5a6")
    with sqlite3.connect(database) as conn:
        assert conn.execute("SELECT practice_seconds_today, practice_date FROM user_stats").fetchone() == (90, "2026-12-13")
        assert not conn.execute("SELECT name FROM sqlite_master WHERE name='practice_days'").fetchall()
