from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # Registers the complete metadata before create_all.
from app.api.song_notes import EditedNote, NotesUpdate, delete_my_song, get_song_notes, save_song_notes
from app.core.database import Base
from app.models.audio_asset import AudioAsset
from app.models.processing_job import ProcessingJob
from app.models.song import Song
from app.models.transcription import Transcription
from app.models.transcription_note import TranscriptionNote
from app.models.user import User
from app.services.music_engine.practice_session_service import _get_song_notes, arrangement_status


def setup(public=False):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    owner = User(id=uuid.uuid4(), email="owner@example.test", full_name="Owner")
    other = User(id=uuid.uuid4(), email="other@example.test", full_name="Other")
    song = Song(id=uuid.uuid4(), title="My upload", bpm=120, is_public=public, created_by=owner.id, source_type="AUDIO")
    asset = AudioAsset(id=uuid.uuid4(), user_id=owner.id, song_id=song.id, original_filename="s.mp3",
                       file_hash_sha256="a" * 64, storage_path="x", format="mp3", file_size_bytes=1)
    job = ProcessingJob(id=uuid.uuid4(), audio_asset_id=asset.id, song_id=song.id, user_id=owner.id)
    transcription = Transcription(id=uuid.uuid4(), processing_job_id=job.id, audio_asset_id=asset.id,
                                  song_id=song.id, model_name="basic-pitch+melody", model_version="test")
    notes = [TranscriptionNote(transcription_id=transcription.id, sequence_index=i, midi_number=pitch, note_name="C4",
                               start_time=i * 0.5, end_time=i * 0.5 + 0.4, duration=0.4, hand="RIGHT", confidence=0.3)
             for i, pitch in enumerate((60, 61, 64))]
    db.add_all([owner, other, song, asset, job, transcription, *notes])
    db.commit()
    return db, owner, other, song


def test_owner_reads_drafts_and_a_checked_save_becomes_the_practised_notes():
    db, owner, _, song = setup()
    draft = get_song_notes(song.id, db, owner)
    assert [n["midi"] for n in draft["notes"]] == [60, 61, 64] and draft["checked"] is False
    assert arrangement_status(db, song) == "unverified"

    # Fix the wrong 61 to 62, add a missing G and save without marking it checked: still a preview.
    fixed = [EditedNote(midi=m, start=s, end=s + 0.45) for m, s in ((60, 0), (62, 0.5), (64, 1.0), (67, 1.5))]
    saved = save_song_notes(song.id, NotesUpdate(notes=fixed), db, owner)
    assert [n["midi"] for n in saved["notes"]] == [60, 62, 64, 67] and saved["source"] == "user-edited"
    assert arrangement_status(db, song) == "unverified"

    saved = save_song_notes(song.id, NotesUpdate(notes=fixed[::-1], checked=True), db, owner)
    assert saved["checked"] is True and arrangement_status(db, song) == "validated"
    lesson = _get_song_notes(db, song)
    assert [n.midi_number for n in lesson] == [60, 62, 64, 67] and lesson[1].measure_number == 1
    assert db.query(Transcription).count() == 3  # earlier versions stay for practice history


def test_only_the_owner_of_a_private_song_can_edit_and_notes_must_be_sane():
    db, owner, other, song = setup()
    for user in (other,):
        with pytest.raises(HTTPException) as error:
            get_song_notes(song.id, db, user)
        assert error.value.status_code == 404
    public_db, public_owner, _, public_song = setup(public=True)
    with pytest.raises(HTTPException):
        save_song_notes(public_song.id, NotesUpdate(notes=[EditedNote(midi=60, start=0, end=1)]), public_db, public_owner)
    for bad in ({"midi": 10, "start": 0, "end": 1}, {"midi": 60, "start": 1, "end": 1}, {"midi": 60, "start": 0, "end": 1, "hand": "BOTH"}):
        with pytest.raises(ValidationError):
            EditedNote(**bad)
    with pytest.raises(ValidationError):
        NotesUpdate(notes=[])


def test_owner_can_delete_their_converted_song_and_nobody_else_can():
    from app.api.deps import visible_song
    db, owner, other, song = setup()
    with pytest.raises(HTTPException):
        delete_my_song(song.id, db, other)
    delete_my_song(song.id, db, owner)
    assert song.deleted_at is not None
    for call in (lambda: visible_song(db, song.id, owner), lambda: get_song_notes(song.id, db, owner),
                 lambda: delete_my_song(song.id, db, owner)):
        with pytest.raises(HTTPException) as error:
            call()
        assert error.value.status_code == 404
