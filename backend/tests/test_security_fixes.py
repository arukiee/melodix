import base64
import io
import json
import secrets
import uuid
import wave
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.config import DEFAULT_SECRET_KEY, Settings
from app.core.database import SessionLocal
from app.factory import create_app
from app.models.processing_job import ProcessingJob
from app.services.auth_service import AuthService


def _register(client):
    email = f"sec_{uuid.uuid4()}@example.com"
    password = secrets.token_urlsafe(18)
    assert client.post("/auth/register", json={"email": email, "full_name": "Sec", "password": password}).is_success
    token = client.post("/auth/login", data={"username": email, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _wav_bytes() -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(22050)
        handle.writeframes(bytes(4096) + uuid.uuid4().bytes)
    return buffer.getvalue()


def test_google_outage_never_accepts_unverified_claims():
    claims = base64.urlsafe_b64encode(json.dumps({"email": "teacher@example.com"}).encode()).decode().rstrip("=")
    forged = f"e30.{claims}.sig"
    with patch("app.services.auth_service.id_token.verify_oauth2_token", side_effect=Exception("Connection refused")):
        with pytest.raises(HTTPException) as err:
            AuthService(db=None).verify_google_token(forged)
    assert err.value.status_code == 503


def test_default_secret_key_is_refused_outside_development():
    with pytest.raises(ValueError):
        Settings(ENVIRONMENT="production", SECRET_KEY=DEFAULT_SECRET_KEY)
    assert Settings(ENVIRONMENT="production", SECRET_KEY="a-real-key").SECRET_KEY == "a-real-key"
    assert Settings(ENVIRONMENT="development", SECRET_KEY=DEFAULT_SECRET_KEY)


def test_job_practice_is_private_and_scored_against_server_notes():
    client = TestClient(create_app())
    owner, peer = _register(client), _register(client)
    melody = [(0.0, 0.5, 60, 80, 0.9), (0.5, 1.0, 62, 80, 0.9), (1.0, 2.0, 64, 80, 0.9)]
    with patch("app.api.import_song._transcribe_melody", return_value=(melody, 120)):
        res = client.post("/api/v1/import/audio", headers=owner,
                          files={"file": ("Mine.wav", io.BytesIO(_wav_bytes()), "audio/wav")})
    assert res.status_code == 200, res.text
    with SessionLocal() as db:
        job_id = str(db.query(ProcessingJob.id).filter(ProcessingJob.song_id == uuid.UUID(res.json()["song_id"])).scalar())

    path = f"/api/v1/practice/jobs/{job_id}"
    assert client.get(path, headers=peer).status_code == 404
    lesson = client.get(path, headers=owner)
    assert lesson.status_code == 200, lesson.text
    mission = next(m for level in lesson.json()["levels"] for m in level["missions"] if m.get("expectedEvents"))
    assert client.patch(f"{path}/missions/{mission['id']}", headers=peer, json={"status": "completed"}).status_code == 404

    # Wrong notes sent as both "played" and "reference" must not score as perfect.
    wrong = [{"note": "A1", "onset": i * 0.5} for i in range(len(mission["expectedEvents"]))]
    payload = dict(segment_id=mission["id"], processing_job_id=job_id, mission_id=mission["id"],
                   student_notes=wrong, reference_notes=wrong)
    assert client.post("/api/v1/practice/score", headers=peer, json=payload).status_code == 404
    scored = client.post("/api/v1/practice/score", headers=owner, json=payload)
    assert scored.status_code == 200, scored.text
    assert scored.json()["segment"]["accuracy_score"] < 1
