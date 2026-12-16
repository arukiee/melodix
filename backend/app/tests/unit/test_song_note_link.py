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


def test_transcribed_notes_get_bar_and_beat_from_the_song_tempo():
    from app.api.import_song import save_transcribed_melody
    db, user, _, _ = setup()
    song = Song(id=uuid.uuid4(), title="Upload", bpm=120)
    db.add(song)
    db.flush()
    melody = [(0.0, 0.5, 60, 80, 0.9), (0.5, 1.0, 62, 80, 0.9), (2.0, 2.5, 64, 80, 0.9), (2.25, 2.5, 65, 80, 0.9)]
    save_transcribed_melody(db, song, user.id, melody, original_filename="u.wav", file_hash="e" * 64,
                            audio_format="wav", file_size_bytes=1, source_type="USER_UPLOAD")
    rows = db.query(TranscriptionNote).join(Transcription).filter(Transcription.song_id == song.id).order_by(
        TranscriptionNote.sequence_index)
    assert [(row.measure_number, row.beat_position) for row in rows] == [(1, 1.0), (1, 2.0), (2, 1.0), (2, 1.5)]


def test_a_transcribed_song_gets_its_three_learnable_levels():
    from app.api.import_song import save_transcribed_melody
    from app.models.difficulty_variant import DifficultyVariant
    db, user, _, _ = setup()
    song = Song(id=uuid.uuid4(), title="Levels upload", bpm=100)
    db.add(song)
    db.flush()
    melody = [(i * 0.6, i * 0.6 + 0.5, 60 + i % 5, 80, 0.9) for i in range(8)] + [(0.0, 2.4, 48, 70, 0.8)]
    save_transcribed_melody(db, song, user.id, melody, original_filename="l.wav", file_hash="7" * 64,
                            audio_format="wav", file_size_bytes=1, source_type="USER_UPLOAD")
    levels = {v.level: v.note_count for v in db.query(DifficultyVariant).filter_by(song_id=song.id)}
    assert set(levels) == {"EASY", "MEDIUM", "HARD"} and levels["MEDIUM"] == levels["EASY"] + 1


def test_a_transcription_records_which_model_path_made_it(monkeypatch):
    import app.api.import_song as import_song
    db, user, _, _ = setup()
    for vocal, expected, digit in ((True, "demucs+torchcrepe", "a"), (False, "basic-pitch+melody", "b")):
        monkeypatch.setattr(import_song, "_vocal_tracking_available", lambda vocal=vocal: vocal)
        song = Song(id=uuid.uuid4(), title=expected, bpm=120)
        db.add(song)
        db.flush()
        import_song.save_transcribed_melody(db, song, user.id, [(0.0, 0.5, 60, 80, 0.9)], original_filename="m.wav",
                                            file_hash=digit * 64, audio_format="wav", file_size_bytes=1,
                                            source_type="USER_UPLOAD")
        assert db.query(Transcription).filter(Transcription.song_id == song.id).one().model_name == expected


def test_the_same_recording_reuses_one_stem_cache_folder(monkeypatch, tmp_path):
    import app.api.import_song as import_song
    monkeypatch.setattr(import_song, "STEM_CACHE_DIR", tmp_path / "stems")
    first, again, other = tmp_path / "a.wav", tmp_path / "b.wav", tmp_path / "c.wav"
    first.write_bytes(b"same audio")
    again.write_bytes(b"same audio")
    other.write_bytes(b"other audio")
    cached = import_song._stem_cache_copy(str(first))
    assert import_song._stem_cache_copy(str(again)) == cached and cached.read_bytes() == b"same audio"
    assert import_song._stem_cache_copy(str(other)).parent != cached.parent


def test_converting_the_same_recording_again_adds_a_newer_transcription():
    from app.api.import_song import save_transcribed_melody
    db, user, _, _ = setup()
    song = Song(id=uuid.uuid4(), title="Again", bpm=120)
    db.add(song)
    db.flush()
    for pitch in (60, 62):
        save_transcribed_melody(db, song, user.id, [(0.0, 0.5, pitch, 80, 0.9)], original_filename="r.wav",
                                file_hash="d" * 64, audio_format="wav", file_size_bytes=1, source_type="USER_UPLOAD")
    assert db.query(Transcription).filter(Transcription.song_id == song.id).count() == 2


def test_varied_note_lengths_reach_the_practice_lessons():
    from app.api.import_song import save_transcribed_melody
    from app.services.music_engine.practice_session_service import curriculum_for_song
    db, user, _, _ = setup()
    song = Song(id=uuid.uuid4(), title="Lengths", bpm=60, created_by=user.id)
    db.add(song)
    db.flush()
    lengths = [0.25, 0.5, 1.0, 2.0] * 3
    starts = [sum(lengths[:i]) for i in range(len(lengths))]
    melody = [(start, start + length, 60 + i % 5, 80, 0.9) for i, (start, length) in enumerate(zip(starts, lengths))]
    save_transcribed_melody(db, song, user.id, melody, original_filename="v.wav", file_hash="f" * 64,
                            audio_format="wav", file_size_bytes=1, source_type="USER_UPLOAD")
    _, curriculum = curriculum_for_song(db, song.id)
    played = {round(event["duration"], 2) for level in curriculum["levels"] for mission in level["missions"]
              for event in mission["expectedEvents"]}
    assert {0.25, 0.5, 1.0, 2.0} <= played
