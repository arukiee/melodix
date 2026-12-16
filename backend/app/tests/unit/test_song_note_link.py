from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # Registers the complete metadata before create_all.
from app.api.practice import NoteResultIn, save_note_results
from app.core.database import Base
from app.models.audio_asset import AudioAsset
from app.models.practice_note_result import PracticeNoteResult
from app.models.practice_session import PracticeSession
from app.models.processing_job import ProcessingJob
from app.models.song import Song
from app.models.transcription import Transcription
from app.models.transcription_note import TranscriptionNote
from app.models.user import User


def song_with_notes(db, user, title, hash_char):
    song = Song(id=uuid.uuid4(), title=title)
    asset = AudioAsset(id=uuid.uuid4(), user_id=user.id, song_id=song.id, original_filename="s.mid",
                       file_hash_sha256=hash_char * 64, storage_path="x", format="mid", file_size_bytes=1)
    job = ProcessingJob(id=uuid.uuid4(), audio_asset_id=asset.id, song_id=song.id, user_id=user.id)
    transcription = Transcription(id=uuid.uuid4(), processing_job_id=job.id, audio_asset_id=asset.id,
                                  song_id=song.id, model_version="test")
    notes = [TranscriptionNote(transcription_id=transcription.id, sequence_index=i, midi_number=60 + i,
                               note_name="C4", start_time=i * 0.5, end_time=i * 0.5 + 0.4, duration=0.4, hand="RIGHT")
             for i in range(2)]
    db.add_all([song, asset, job, transcription, *notes])
    db.commit()
    return song, notes


def setup():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(id=uuid.uuid4(), email="linker@example.test", full_name="Linker")
    db.add(user)
    db.commit()
    song, notes = song_with_notes(db, user, "Linked", "c")
    session = PracticeSession(user_id=user.id, song_id=song.id, phase=1, accuracy=50)
    db.add(session)
    db.commit()
    return db, user, session, notes


def test_note_results_keep_their_song_note_and_still_save_without_one():
    db, user, session, notes = setup()
    save_note_results(session.id, [
        NoteResultIn(expected_pitch=60, played_pitch=60, result_type="correct", timing_offset_ms=10,
                     transcription_note_id=notes[0].id),
        NoteResultIn(expected_pitch=61, result_type="missed"),
    ], db, user)
    stored = {row.expected_pitch: row.transcription_note_id for row in db.query(PracticeNoteResult)}
    assert stored == {60: notes[0].id, 61: None}


def test_a_note_from_another_song_is_refused():
    db, user, session, _ = setup()
    _, other_notes = song_with_notes(db, user, "Other", "d")
    with pytest.raises(HTTPException) as refused:
        save_note_results(session.id, [NoteResultIn(expected_pitch=60, result_type="missed",
                                                    transcription_note_id=other_notes[0].id)], db, user)
    assert refused.value.status_code == 422
    assert db.query(PracticeNoteResult).count() == 0


def test_expected_events_carry_their_song_note_id():
    from app.services.music_engine.curriculum import _to_event
    db, _, _, notes = setup()
    assert _to_event(notes[1])["note_id"] == notes[1].id
