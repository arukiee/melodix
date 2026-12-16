from __future__ import annotations

import uuid
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # Registers the complete metadata before create_all.
from app.core.database import Base
from app.models.difficulty_note import DifficultyNote
from app.services.music_engine.learnable import easy_key_shift, make_learnable, store_learnable_levels

D_MAJOR_RUN = [62, 64, 66, 67, 69, 71, 73, 74] * 2
D_MAJOR_RUN[9] = 64 + 19  # one leap of more than an octave


def song_notes():
    """2 s at 120 bpm: a 16th-note melody run in D major over two left-hand triads."""
    right = [SimpleNamespace(id=i + 1, sequence_index=i, midi_number=p, start_time=i * 0.125, end_time=i * 0.125 + 0.125)
             for i, p in enumerate(D_MAJOR_RUN)]
    left = [SimpleNamespace(id=100 + i, sequence_index=50 + i, midi_number=p, start_time=start, end_time=start + 1.0)
            for i, (p, start) in enumerate([(50, 0.0), (54, 0.0), (57, 0.0), (43, 1.0), (47, 1.0), (50, 1.0)])]
    return right + left


def test_the_easy_key_is_the_nearest_of_c_g_f_major_or_a_e_d_minor():
    scale = lambda root, steps: [(root + step, 1.0) for step in steps] + [(root, 3.0)]
    major, minor = (0, 2, 4, 5, 7, 9, 11), (0, 2, 3, 5, 7, 8, 10)
    assert easy_key_shift(scale(62, major)) == -2   # D major -> C major
    assert easy_key_shift(scale(70, major)) == 2    # B flat major -> C major
    assert easy_key_shift(scale(64, minor)) == 0    # E minor is already easy
    assert easy_key_shift([]) == 0


def test_easy_is_a_thinned_right_hand_on_an_eighth_note_grid_without_big_leaps():
    notes = make_learnable(song_notes(), "EASY", 120, -2)
    assert notes and {n["hand"] for n in notes} == {"RIGHT"}
    starts = [n["start_time"] for n in notes]
    assert all(abs(s / 0.25 - round(s / 0.25)) < 1e-6 for s in starts)  # 8th notes at 120 bpm
    assert all(sum(s <= other < s + 1 for other in starts) <= 3 for s in starts)
    assert all(60 <= n["midi_number"] <= 84 for n in notes)
    assert all(abs(b["midi_number"] - a["midi_number"]) <= 12 for a, b in zip(notes, notes[1:]))


def test_medium_adds_one_root_per_chord_and_hard_adds_whole_triads_in_the_left_hand_range():
    medium = [n for n in make_learnable(song_notes(), "MEDIUM", 120, -2) if n["hand"] == "LEFT"]
    hard = [n for n in make_learnable(song_notes(), "HARD", 120, -2) if n["hand"] == "LEFT"]
    assert [(n["start_time"], n["source"].id) for n in medium] == [(0.0, 100), (1.0, 103)]
    assert len(hard) == 6 and all(41 <= n["midi_number"] <= 59 for n in hard)
    assert [n["midi_number"] for n in hard[:3]] == [48, 52, 55]  # D major triad moved to C major


def test_levels_are_stored_as_difficulty_variants_that_keep_their_source_notes():
    from app.models.audio_asset import AudioAsset
    from app.models.processing_job import ProcessingJob
    from app.models.song import Song
    from app.models.transcription import Transcription
    from app.models.transcription_note import TranscriptionNote
    from app.models.user import User

    db = sessionmaker(bind=create_engine("sqlite://"))()
    Base.metadata.create_all(db.get_bind())
    user = User(id=uuid.uuid4(), email="levels@example.test", full_name="Levels")
    song = Song(id=uuid.uuid4(), title="Levels", bpm=120)
    asset = AudioAsset(id=uuid.uuid4(), user_id=user.id, song_id=song.id, original_filename="l.wav",
                       file_hash_sha256="9" * 64, storage_path="x", format="wav", file_size_bytes=1)
    job = ProcessingJob(id=uuid.uuid4(), audio_asset_id=asset.id, song_id=song.id, user_id=user.id)
    transcription = Transcription(id=uuid.uuid4(), processing_job_id=job.id, audio_asset_id=asset.id,
                                  song_id=song.id, model_version="test")
    db.add_all([user, song, asset, job, transcription] + [
        TranscriptionNote(transcription_id=transcription.id, sequence_index=n.sequence_index, midi_number=n.midi_number,
                          note_name="x", start_time=n.start_time, end_time=n.end_time,
                          duration=n.end_time - n.start_time) for n in song_notes()])
    db.flush()
    for _ in range(2):  # rerunning replaces the levels instead of failing on the unique constraint
        variants = store_learnable_levels(db, transcription, 120)
        db.commit()
    assert sorted(variants) == ["EASY", "HARD", "MEDIUM"]
    assert variants["EASY"].hands_used == "RH" and variants["HARD"].hands_used == "BOTH"
    stored = db.query(DifficultyNote).filter_by(difficulty_variant_id=variants["HARD"].id).all()
    assert len(stored) == variants["HARD"].note_count and all(note.source_note_id for note in stored)
    assert db.query(DifficultyNote).count() == sum(v.note_count for v in variants.values())


def test_stages_one_to_seven_practise_the_easy_key_and_the_full_song_keeps_the_original():
    from app.api.import_song import save_transcribed_melody
    from app.models.song import Song
    from app.models.transcription_note import TranscriptionNote
    from app.models.user import User
    from app.models.difficulty_variant import DifficultyVariant
    from app.services.music_engine.practice_session_service import curriculum_for_song

    db = sessionmaker(bind=create_engine("sqlite://"))()
    Base.metadata.create_all(db.get_bind())
    user = User(id=uuid.uuid4(), email="stages@example.test", full_name="Stages")
    song = Song(id=uuid.uuid4(), title="In D", bpm=120)
    db.add_all([user, song])
    db.flush()
    melody = [(i * 0.5, i * 0.5 + 0.45, p, 80, 0.9) for i, p in enumerate([62, 64, 66, 67, 69, 71, 73, 74] * 2)]
    melody += [(0.0, 4.0, p, 70, 0.8) for p in (50, 54, 57)]  # a left-hand D major chord
    save_transcribed_melody(db, song, user.id, melody, original_filename="d.wav", file_hash="8" * 64,
                            audio_format="wav", file_size_bytes=1, source_type="USER_UPLOAD")
    db.query(TranscriptionNote).filter(TranscriptionNote.midi_number < 60).update({"hand": "LEFT"})
    db.query(DifficultyVariant).delete()  # levels were built before the hands were set; rebuild on open
    db.commit()
    source_ids = {note.id for note in db.query(TranscriptionNote)}
    _, curriculum = curriculum_for_song(db, song.id)
    first = curriculum["levels"][0]["missions"][-1]["expectedEvents"]
    full_song = curriculum["levels"][4]["missions"][0]["expectedEvents"]
    assert first[0]["note"] == "C4" and {e["note_id"] for e in first} <= source_ids  # D major moved to C major
    assert full_song[0]["note"] == "D4"


def test_a_recording_imported_before_levels_existed_gets_them_when_opened():
    from app.api.import_song import save_transcribed_melody
    from app.models.difficulty_variant import DifficultyVariant
    from app.models.song import Song
    from app.models.user import User
    from app.services.music_engine.practice_session_service import curriculum_for_song

    db = sessionmaker(bind=create_engine("sqlite://"))()
    Base.metadata.create_all(db.get_bind())
    user = User(id=uuid.uuid4(), email="older@example.test", full_name="Older")
    song = Song(id=uuid.uuid4(), title="Older import", bpm=120, educational_category="Beginner Foundation")
    db.add_all([user, song])
    db.flush()
    melody = [(i * 0.5, i * 0.5 + 0.45, p, 80, 0.9) for i, p in enumerate([62, 64, 66, 67, 69, 71, 73, 74])]
    save_transcribed_melody(db, song, user.id, melody, original_filename="o.wav", file_hash="6" * 64,
                            audio_format="wav", file_size_bytes=1, source_type="USER_UPLOAD")
    db.query(DifficultyNote).delete()
    db.query(DifficultyVariant).delete()
    db.commit()
    # An old full-mix transcription (every note RIGHT) has no real left hand: no levels, original notes.
    _, curriculum = curriculum_for_song(db, song.id)
    assert db.query(DifficultyVariant).filter_by(song_id=song.id).count() == 0
    assert curriculum["levels"][0]["missions"][-1]["expectedEvents"][0]["note"] == "D4"
    from app.models.transcription_note import TranscriptionNote
    db.add(TranscriptionNote(transcription_id=db.query(TranscriptionNote).first().transcription_id, sequence_index=99,
                             midi_number=50, note_name="D3", start_time=0.0, end_time=2.0, duration=2.0, hand="LEFT"))
    db.commit()
    _, curriculum = curriculum_for_song(db, song.id)
    assert db.query(DifficultyVariant).filter_by(song_id=song.id).count() == 3
    assert curriculum["levels"][0]["missions"][-1]["expectedEvents"][0]["note"] == "C4"
