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


def test_private_two_hand_midi_requires_review_and_keeps_the_source_score():
    from pathlib import Path
    import secrets

    client = TestClient(create_app())

    def register():
        email = f"piano_{uuid.uuid4()}@example.com"
        password = secrets.token_urlsafe(18)
        res = client.post("/auth/register", json={"email": email, "password": password, "full_name": "Piano"})
        assert res.is_success, res.text
        token = client.post("/auth/login", data={"username": email, "password": password}).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    owner, peer = register(), register()
    fixture = Path(__file__).parents[1] / "app" / "tests" / "fixtures" / "Two Lanterns.mid"
    imported = client.post("/api/v1/import/commit", headers=owner,
                           files={"file": (fixture.name, fixture.read_bytes(), "audio/midi")})
    assert imported.is_success, imported.text
    song = imported.json()["song_id"]
    path = f"/api/v1/practice/songs/{song}"
    for headers, visible in [(owner, True), (peer, False)]:
        library = client.get("/songs", headers=headers).json()
        assert any(row["id"] == song for row in library) == visible
    assert client.get(path, headers=peer).status_code == 404
    lesson = client.get(path, headers=owner).json()
    assert lesson["review_required"]
    mission = lesson["levels"][0]["missions"][0]
    target = mission["id"]
    presses = [{"note": name, "onset": i / 0.75} for i, name in enumerate(["E4", "G4", "A4", "F4"])]
    payload = dict(segment_id=target, song_id=song, mission_id=target, tempo_scale=0.75,
                   student_notes=presses, reference_notes=[{"note": "A1", "onset": 0}])
    score = "/api/v1/practice/score"
    assert client.post(score, headers=owner, json=payload).status_code == 409
    update = f"{path}/missions/{target}"
    assert client.patch(update, headers=owner, json={"status": "completed"}).status_code == 409
    payload["reviewed_mission_id"] = target
    assert client.post(score, headers=peer, json=payload).status_code == 404
    saved = client.post(score, headers=owner, json=payload)
    assert saved.status_code == 200, saved.text
    assert saved.json()["segment"]["accuracy_score"] == 1
    assert client.patch(update, headers=owner, json={"status": "completed", "reviewed_mission_id": target}).is_success
    resumed = client.get(path, headers=owner).json()
    assert resumed["completed_mission_ids"] == [target]
    assert resumed["current_mission_id"] == lesson["levels"][0]["missions"][1]["id"]
