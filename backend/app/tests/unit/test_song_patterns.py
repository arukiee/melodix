from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # Registers the complete metadata before create_all.
from app.core.database import Base
from app.models.audio_asset import AudioAsset
from app.models.practice_note_result import PracticeNoteResult
from app.models.practice_session import PracticeSession
from app.models.processing_job import ProcessingJob
from app.models.song import Song
from app.models.transcription import Transcription
from app.models.transcription_note import TranscriptionNote
from app.models.user import User
from app.services.song_patterns import interval_class, song_mistake_patterns

NOW = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)
PITCHES = [60, 62, 64, 65, 67, 65, 64, 62, 60, 64, 67, 72, 71, 67, 64, 60]  # 4 bars of 4 quarter notes at 120 bpm


def build_song():
    db = sessionmaker(bind=create_engine("sqlite://"))()
    Base.metadata.create_all(db.get_bind())
    user = User(id=uuid.uuid4(), email="patterns@example.test", full_name="Patterns")
    song = Song(id=uuid.uuid4(), title="Pattern song", bpm=120)
    asset = AudioAsset(id=uuid.uuid4(), user_id=user.id, song_id=song.id, original_filename="p.mid",
                       file_hash_sha256="f" * 64, storage_path="x", format="mid", file_size_bytes=1)
    job = ProcessingJob(id=uuid.uuid4(), audio_asset_id=asset.id, song_id=song.id, user_id=user.id)
    transcription = Transcription(id=uuid.uuid4(), processing_job_id=job.id, audio_asset_id=asset.id,
                                  song_id=song.id, model_version="test")
    notes = [TranscriptionNote(transcription_id=transcription.id, sequence_index=i, midi_number=pitch, note_name="x",
                               start_time=i * 0.5, end_time=i * 0.5 + 0.4, duration=0.4, hand="RIGHT",
                               measure_number=i // 4 + 1, beat_position=float(i % 4 + 1))
             for i, pitch in enumerate(PITCHES)]
    db.add_all([user, song, asset, job, transcription, *notes])
    db.commit()
    return db, user, song, notes


def play(db, user, song, notes, sessions, outcome):
    """outcome(note) -> (result_type, played_pitch, offset_ms) for every note, once per session."""
    for day in range(sessions):
        session = PracticeSession(user_id=user.id, song_id=song.id, phase=1, accuracy=0,
                                  created_at=NOW - timedelta(days=sessions - day))
        db.add(session)
        db.flush()
        for note in notes:
            result, played, offset = outcome(note)
            db.add(PracticeNoteResult(practice_session_id=session.id, user_id=user.id,
                                      expected_pitch=note.midi_number, played_pitch=played, result_type=result,
                                      timing_offset_ms=offset, transcription_note_id=note.id,
                                      created_at=NOW - timedelta(days=sessions - day)))
    db.commit()


def last_bar_wrong(note):
    if note.measure_number == 4:
        return "wrong_pitch", note.midi_number + 2, 0
    return "correct", note.midi_number, 0


def test_nothing_is_judged_before_three_sessions_and_fifty_notes():
    db, user, song, notes = build_song()
    play(db, user, song, notes, 2, last_bar_wrong)
    report = song_mistake_patterns(db, user.id, song.id, NOW)
    assert report["enough_data"] is False
    assert (report["sessions"], report["note_results"]) == (2, 32)
    assert report["bars"] == [] and report["confusions"] == []


def test_the_bar_that_is_always_wrong_is_the_weakest_and_its_mix_ups_are_confusions():
    db, user, song, notes = build_song()
    play(db, user, song, notes, 4, last_bar_wrong)
    report = song_mistake_patterns(db, user.id, song.id, NOW)
    assert report["enough_data"] and report["linked_note_results"] == 64
    assert report["bars"][0]["key"] == 4 and report["bars"][0]["review_due"]
    assert not any(bar["review_due"] for bar in report["bars"][1:])
    assert {(c["expected"], c["played"]) for c in report["confusions"]} == {("B4", "C#5"), ("G4", "A4"), ("E4", "F#4"), ("C4", "D4")}
    assert report["hands"] == [] or report["hands"][0]["weak"] is False  # one hand only: nothing to compare


def test_slow_steady_play_is_dragging_not_every_note_late_and_one_late_bar_stands_out():
    db, user, song, notes = build_song()
    # 10% slower than the song after a 300 ms late start; bar 2 another 300 ms behind.
    play(db, user, song, notes, 4, lambda note: (
        "late", note.midi_number, round(300 + 100 * note.start_time + (300 if note.measure_number == 2 else 0))))
    timing = song_mistake_patterns(db, user.id, song.id, NOW)["timing"]
    assert timing["label"] == "dragging"
    assert [(bar["bar"], bar["label"]) for bar in timing["bars"]] == [(2, "late")]


def test_interval_classes():
    assert [interval_class(n) for n in (0, 2, -3, 7, -12)] == ["repeat", "step up", "skip down", "leap up", "big leap down"]


def test_song_patterns_endpoint_hides_another_users_private_song():
    import pytest
    from fastapi import HTTPException
    from app.api.progress_mistakes import progress_mistakes
    db, user, song, notes = build_song()
    song.is_public, song.created_by = False, user.id
    stranger = User(id=uuid.uuid4(), email="stranger@example.test", full_name="Stranger")
    db.add(stranger)
    db.commit()
    play(db, user, song, notes, 1, last_bar_wrong)
    assert progress_mistakes(db, user, song_id=song.id)["sessions"] == 1
    with pytest.raises(HTTPException) as hidden:
        progress_mistakes(db, stranger, song_id=song.id)
    assert hidden.value.status_code == 404
    assert "weakest_notes" in progress_mistakes(db, user)


def test_song_review_loops_the_weak_bar_drills_its_confusions_and_ends_on_strong_bars():
    from app.api.practice import create_adaptive_practice
    db, user, song, notes = build_song()
    play(db, user, song, notes, 4, last_bar_wrong)
    rounds = create_adaptive_practice(db, user, song_id=song.id)["rounds"]
    loop = rounds[0]
    assert (loop["type"], loop["bar"], loop["tempo_percent"]) == ("loop_bar", 4, [60, 80])
    assert loop["note_ids"] == [notes[11].id] + [n.id for n in notes[12:]]
    assert [(e["note_id"], e["relative_time"]) for e in loop["events"]][:2] == [(notes[11].id, 0.0), (notes[12].id, 0.5)]
    # Skips down only happen in bar 4, so they are a weak interval class too.
    assert [r["type"] for r in rounds] == ["loop_bar", "leap_drill"] + ["confusion_pair"] * 4 + ["confidence_bar"] * 3
    assert rounds[1]["interval"] == "skip down"
    assert [e["note"] for e in rounds[1]["events"][:2]] == ["B4", "G4"]  # the song's own skip down, 71 -> 67
    assert [e["note"] for e in rounds[2]["events"][:2]] == ["B4", "C#5"]  # expected, then the note played instead
    assert 4 not in [r["bar"] for r in rounds if r["type"] == "confidence_bar"]


def test_song_review_says_so_when_there_is_not_enough_data():
    from app.api.practice import create_adaptive_practice
    db, user, song, notes = build_song()
    play(db, user, song, notes, 1, last_bar_wrong)
    result = create_adaptive_practice(db, user, song_id=song.id)
    assert (result["title"], result["rounds"]) == ("Not enough data yet", [])


def test_a_private_transcribed_song_cannot_be_practised_or_assigned_by_others():
    import pytest
    from fastapi import HTTPException
    from app.api.practice import get_song_practice
    from app.api.songs import AssignSongRequest, assign_song_to_class
    db, user, song, _ = build_song()
    song.is_public, song.created_by, song.educational_category = False, user.id, "Transcribed"
    stranger = User(id=uuid.uuid4(), email="other@example.test", full_name="Other", role="TEACHER")
    db.add(stranger)
    db.commit()
    with pytest.raises(HTTPException) as hidden:
        get_song_practice(song.id, db, stranger)
    assert hidden.value.status_code == 404
    with pytest.raises(HTTPException) as unassignable:
        assign_song_to_class(song.id, AssignSongRequest(class_name="Class"), db, stranger)
    assert unassignable.value.status_code == 404
    user.role = "TEACHER"
    db.commit()
    with pytest.raises(HTTPException) as private:
        assign_song_to_class(song.id, AssignSongRequest(class_name="Class"), db, user)
    assert private.value.status_code == 403
    assert get_song_practice(song.id, db, user)["song_id"] == str(song.id)
