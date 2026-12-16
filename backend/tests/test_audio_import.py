import io
import uuid
import wave
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.factory import create_app


def _wav_bytes() -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(22050)
        handle.writeframes(bytes(4096) + uuid.uuid4().bytes)  # unique hash per run
    return buffer.getvalue()


def test_audio_upload_becomes_a_practicable_song():
    client = TestClient(create_app())
    email = f"audio_{uuid.uuid4()}@example.com"
    assert client.post("/auth/register", json={"email": email, "full_name": "Audio", "password": "password123"}).status_code == 200
    token = client.post("/auth/login", data={"username": email, "password": "password123"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    melody = [(0.0, 0.5, 60, 80, 0.9), (0.5, 1.0, 62, 80, 0.9), (1.0, 2.0, 64, 80, 0.9)]
    audio = _wav_bytes()

    with patch("app.api.import_song._transcribe_melody", return_value=(melody, 120)) as transcribe:
        res = client.post("/api/v1/import/audio", headers=headers,
                          files={"file": ("My Song.wav", io.BytesIO(audio), "audio/wav")})
        assert res.status_code == 200, res.text
        song_id = res.json()["song_id"]
        again = client.post("/api/v1/import/audio", headers=headers,
                            files={"file": ("My Song.wav", io.BytesIO(audio), "audio/wav")})
        assert again.json()["song_id"] == song_id
        assert transcribe.call_count == 1

    practice = client.get(f"/api/v1/practice/songs/{song_id}", headers=headers)
    assert practice.status_code == 200, practice.text
    body = practice.json()
    notes = [event["note"] for group in body.get("levels", []) + body.get("phases", [])
             for mission in group["missions"] for event in mission.get("expectedEvents", [])]
    assert {"C4", "D4", "E4"} <= set(notes)


def test_audio_upload_rejects_non_audio():
    client = TestClient(create_app())
    email = f"audio_{uuid.uuid4()}@example.com"
    client.post("/auth/register", json={"email": email, "full_name": "Audio", "password": "password123"})
    token = client.post("/auth/login", data={"username": email, "password": "password123"}).json()["access_token"]
    res = client.post("/api/v1/import/audio", headers={"Authorization": f"Bearer {token}"},
                      files={"file": ("notes.txt", io.BytesIO(b"hello" * 100), "text/plain")})
    assert res.status_code == 415
