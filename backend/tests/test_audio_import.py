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


def test_audio_preview_keeps_piano_and_vocal_results_separate():
    client = TestClient(create_app())
    email = f"audio_{uuid.uuid4()}@example.com"
    assert client.post("/auth/register", json={"email": email, "full_name": "Audio", "password": "password123"}).status_code == 200
    token = client.post("/auth/login", data={"username": email, "password": "password123"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    melody = [(0.0, 0.5, 60, 80, 0.9), (0.5, 1.0, 62, 80, 0.9), (1.0, 2.0, 64, 80, 0.9),
              (2.5, 2.9, 57, 80, 0.9), (3.1, 3.5, 57, 80, 0.9)]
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

    full_mix = body["levels"][-1]["missions"][-1]["expectedEvents"]
    assert [(e["midi"], e["relative_time"], round(e["duration"], 3), e["hand"]) for e in full_mix] == [
        (pitch, start, round(end-start, 3), "right") for start, end, pitch, *_ in melody
    ]
    assert body["arrangement_status"] == "unverified" and not body["review_required"]
    metadata = {"id": song_id, "provider": "YouTube", "title": "My Song", "artist": "Unknown"}
    with patch("app.api.songs.search_engine.get_provider") as provider:
        assert client.post("/songs/import_from_search", headers=headers, json=metadata).status_code == 422
        provider.assert_not_called()
    metadata["provider"] = "Local Library"
    assert client.post("/songs/import_from_search", headers=headers, json=metadata).status_code == 422
    for suffix in ("yt", "json"):
        response = client.post("/api/v1/import/preview", headers=headers,
                               files={"file": (f"listing.{suffix}", b'{"title":"My Song"}', "application/json")})
        assert response.status_code == 415

    chord = [(0.25, 1.25, 48, 80, 0.9), (0.25, 0.75, 64, 90, 0.9)]
    with patch("app.api.import_song._transcribe_melody", return_value=(chord, 90)) as transcribe:
        for _ in range(2):
            response = client.post("/api/v1/import/audio?piano=true", headers=headers,
                                   files={"file": ("My Song.wav", audio, "audio/wav")})
            assert response.is_success, response.text
            piano = response.json()["song_id"]
            assert piano != song_id
        assert transcribe.call_count == 1
        assert transcribe.call_args.args[-1] is True
    preview = client.get(f"/api/v1/practice/songs/{piano}", headers=headers).json()
    session = dict(song_id=piano, phase=1, accuracy=100)
    assert client.post("/students/me/sessions", headers=headers, json=session).status_code == 409
    assert client.get("/students/me/sessions", headers=headers).json() == []
    assert preview["arrangement_status"] == "unverified" and not preview["review_required"]
    full = preview["levels"][-1]["missions"][-1]
    assert sorted((e["note"], e["relative_time"], e["duration"]) for e in full["expectedEvents"]) == [
        ("C3", 0.25, 1.0), ("E4", 0.25, 0.5)]
    target = full["id"]
    payload = dict(segment_id=target, song_id=piano, mission_id=target, reviewed_mission_id=target,
                   student_notes=[{"note": "C3", "onset": 0.25}], reference_notes=[{"note": "C3", "onset": 0.25}])
    assert client.post("/api/v1/practice/score", headers=headers, json=payload).status_code == 409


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
    credit = dict(song_id=song, phase=1, accuracy=100)
    assert client.post("/students/me/sessions", headers=peer, json=credit).status_code == 404
    assert client.get("/students/me/sessions", headers=peer).json() == []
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
    payload.update(reviewed_mission_id=target, attempt_id=str(uuid.uuid4()))
    assert client.post(score, headers=peer, json=payload).status_code == 404
    saved = client.post(score, headers=owner, json=payload)
    assert saved.status_code == 200, saved.text
    assert saved.json()["segment"]["accuracy_score"] == 1
    assert client.post("/students/me/sessions", headers=owner, json=credit).status_code == 422
    assert client.post(score, headers=owner, json=payload).json() == saved.json()
    assert client.post(score, headers=owner, json={**payload, "student_notes": presses[:1]}).status_code == 409
    session_id = saved.json()["session_id"]
    sessions = client.get("/students/me/sessions", headers=owner).json()
    assert len(sessions) == 1 and sessions[0]["id"] == session_id
    assert sessions[0]["accuracy"] == 100 and sessions[0]["bpm"] == 45
    assert client.post(f"/api/v1/practice/sessions/{session_id}/note-results", headers=owner,
                       json=[{"expected_pitch": 60, "result_type": "correct"}]).status_code == 409
    for bad in [{"accuracy": 100}, {"attempt_id": "bad"}, {"student_notes": []}, {"student_notes": presses[::-1]},
                {"student_notes": [{"note": "H4", "onset": 0}]}, {"segment_id": "unknown"}]:
        assert client.post(score, headers=owner, json={**payload, **bad}).status_code == 422
    invalid = dict(payload, mission_id="invalid", reviewed_mission_id="invalid", segment_id="invalid")
    assert client.post(score, headers=owner, json=invalid).status_code == 409
    assert client.patch(update, headers=owner, json={"status": "completed", "score": 0, "reviewed_mission_id": target}).is_success
    resumed = client.get(path, headers=owner).json()
    assert resumed["completed_mission_ids"] == [target]
    assert resumed["mission_scores"][target]["overall_score"] == 1
    assert resumed["current_mission_id"] == lesson["levels"][0]["missions"][1]["id"]
    assert resumed["levels"][0]["missions"][0]["expectedEvents"] == mission["expectedEvents"]

    # Same tempo and source. No release evidence on E4, missing G4, short A4.
    payload["student_notes"] = [presses[0], {**presses[2], "duration": .15}, {**presses[3], "duration": 1.2}]
    payload["attempt_id"] = str(uuid.uuid4())
    retry = client.post(score, headers=owner, json=payload).json()["segment"]
    assert retry["accuracy_score"] == .75
    state_path = "/api/v1/curriculum/student/state"
    assert song not in client.get(state_path, headers=peer).json()["performance_history"]
    history = client.get(state_path, headers=owner).json()["performance_history"][song]
    attempts, = history.values()
    assert len(attempts) == 2
    assert all(note["tags"] == ["correct"] and note["held"] is None for note in attempts[0]["notes"])
    notes = attempts[1]["notes"]
    assert [n["event_id"] for n in notes] == [e["id"] for e in mission["expectedEvents"]]
    assert all(n["hand"] == "right" for n in notes)
    assert notes[1]["played"] is None and "missed" in notes[1]["tags"]
    assert notes[2]["tags"] == ["correct", "held_short"] and notes[2]["held"] == .15
    assert notes[3]["tags"] == ["correct"]


def test_vocal_preview_keeps_low_register(tmp_path, monkeypatch):
    import numpy as np
    import soundfile as sf
    from app.api import import_song
    from app.services.music_engine import melody_extractor as ex

    audio = tmp_path / "vocal.wav"
    sf.write(audio, np.full(44100, .2), 22050)
    monkeypatch.setattr(import_song, "STEM_CACHE_DIR", tmp_path)
    monkeypatch.setattr(import_song, "_vocal_tracking_available", lambda: True)
    monkeypatch.setattr(ex, "separate_stems", lambda path: {})
    monkeypatch.setattr(ex, "select_melody_stem", lambda stems: (audio, "vocals", .1))
    monkeypatch.setattr(ex, "track_melody", lambda path: {})
    monkeypatch.setattr(ex, "pitch_curve_to_notes", lambda *args, **kwargs: [
        dict(onset=i * .5, duration=.5, midi=m, velocity=90) for i, m in enumerate([55, 57, 59])
    ])
    with patch("librosa.beat.beat_track", return_value=(120, np.arange(4) * .5)):
        notes, _ = import_song._transcribe_melody(str(audio), audio.name)
    assert [(a, b, m) for a, b, m, *_ in notes] == [(0, .5, 55), (.5, 1, 57), (1, 1.5, 59)]
