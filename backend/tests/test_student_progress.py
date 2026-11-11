import uuid
import pytest
from fastapi.testclient import TestClient
from app.factory import create_app
from app.models.user import User
from app.models.song import Song
from app.core.database import SessionLocal

def test_student_progress_endpoints():
    app = create_app()
    client = TestClient(app)

    db = SessionLocal()
    song = db.query(Song).first()
    assert song is not None, "A song must exist"

    # Register and login test user
    email = f"student_{uuid.uuid4()}@example.com"
    pwd = "password123"
    reg_res = client.post("/auth/register", json={"email": email, "full_name": "Test Student", "password": pwd})
    assert reg_res.status_code == 200, reg_res.text

    login_res = client.post("/auth/login", data={"username": email, "password": pwd})
    assert login_res.status_code == 200, f"Login failed: {login_res.text}"
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Record 3 sessions to test rolling average & mastery
    for i in range(3):
        rec_res = client.post("/students/me/sessions", headers=headers, json={
            "song_id": str(song.id),
            "phase": 1,
            "accuracy": 92.0,
            "pitch_score": 95.0,
            "rhythm_score": 90.0,
            "bpm": song.bpm or 100,
            "target_bpm": song.bpm or 100,
            "duration_seconds": 60
        })
        assert rec_res.status_code == 201, rec_res.text
        data = rec_res.json()
        assert data["accuracy"] == 92.0

    # Get stats
    stats_res = client.get("/students/me/stats", headers=headers)
    assert stats_res.status_code == 200
    stats = stats_res.json()
    assert stats["total_sessions"] >= 3
    assert stats["total_xp"] > 0
    assert stats["level"] >= 1

    # Get progress
    prog_res = client.get("/students/me/progress", headers=headers)
    assert prog_res.status_code == 200
    prog = prog_res.json()
    assert len(prog) >= 1
    song_p = next((p for p in prog if p["song_id"] == str(song.id)), None)
    assert song_p is not None
    phase1 = next(ph for ph in song_p["phases"] if ph["phase"] == 1)
    assert phase1["mastered"] is True
    assert phase1["accuracy"] == 92.0

    db.close()
