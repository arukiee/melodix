import uuid
from fastapi.testclient import TestClient
from app.factory import create_app

def test_student_progress_endpoints(ode_attempt):
    app = create_app()
    client = TestClient(app)

    song_id, attempt = ode_attempt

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
        rec_res = client.post("/api/v1/practice/score", headers=headers,
                              json=attempt(client, headers, full_speed=True))
        assert rec_res.status_code == 200, rec_res.text
        assert rec_res.json()["segment"]["accuracy_score"] == 1

    review = client.post("/api/v1/practice/adaptive", params={"song_id": song_id}, headers=headers)
    assert review.status_code == 200, review.text
    assert review.json()["patterns"]["enough_data"]

    # Get stats
    stats_res = client.get("/students/me/stats", headers=headers)
    assert stats_res.status_code == 200
    stats = stats_res.json()
    assert stats["total_sessions"] == 3
    assert stats["total_xp"] > 0
    assert stats["level"] >= 1

    # Get progress
    prog_res = client.get("/students/me/progress", headers=headers)
    assert prog_res.status_code == 200
    prog = prog_res.json()
    assert len(prog) >= 1
    song_p = next((p for p in prog if p["song_id"] == song_id), None)
    assert song_p is not None
    phase1 = next(ph for ph in song_p["phases"] if ph["phase"] == 1)
    assert phase1["mastered"] is True
    assert phase1["accuracy"] == 100.0
