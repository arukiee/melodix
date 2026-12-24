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


def test_recording_correction_is_private_reviewable_and_keeps_source_ids():
    from app.api.song_notes import PhraseCorrection, save_correction
    from app.services.music_engine.practice_session_service import curriculum_for_song, reviewable_midi

    db, owner, peer, song = setup()
    song.educational_category = "Transcribed"
    db.commit()
    raw = get_song_notes(song.id, db, owner)
    ids = [n["id"] for n in raw["notes"]]
    notes = [dict(source_id=ids[0], midi=72, start=0., end=.45),
             dict(source_id=ids[1], midi=62, start=.5, end=.75),
             dict(source_id=None, midi=67, start=1., end=1.5)]
    def edit(items=notes, **options):
        return PhraseCorrection(phrase=1, reviewed=options.get("reviewed", True), notes=items)

    with pytest.raises(HTTPException) as denied:
        save_correction(song.id, edit(), db, peer)
    assert denied.value.status_code == 404
    with pytest.raises(HTTPException):
        save_song_notes(song.id, NotesUpdate(notes=notes, checked=True), db, owner)
    for invalid in [edit(reviewed=False), edit(notes+[notes[0]]), edit([dict(notes[0], source_id=99999)]),
                    edit([dict(notes[0], end=31)]), edit([dict(notes[0], end=12)]),
                    edit(notes+[dict(notes[0], source_id=None, start=.1)])]:
        with pytest.raises(HTTPException):
            save_correction(song.id, invalid, db, owner)
    for bad in [[], notes*9, [dict(notes[0], midi=109)], [dict(notes[0], start=-1)]]:
        with pytest.raises(ValidationError):
            edit(bad)
    saved = uuid.UUID(save_correction(song.id, edit(), db, owner)["song_id"])
    assert saved != song.id and get_song_notes(song.id, db, owner) == raw
    assert arrangement_status(db, song) == "unverified" and not reviewable_midi(song)
    copy, lesson = curriculum_for_song(db, saved)
    assert copy.created_by == owner.id and not copy.is_public and lesson["review_required"]
    assert copy.missions[-1]["correction"]["source_note_ids"] == ids
    assert [n["source_note_id"] for n in copy.missions[-1]["timedNotes"]] == ids[:2]+[None]
    events = lesson["levels"][-1]["missions"][-1]["expectedEvents"]
    assert [(e["midi"], e["relative_time"], e["duration"]) for e in events] == [(72, 0., .45), (62, .5, .25), (67, 1., .5)]
    assert events == curriculum_for_song(db, saved)[1]["levels"][-1]["missions"][-1]["expectedEvents"]


def test_suggested_left_is_explicit_bounded_and_never_replaces_melody():
    from app.api.song_notes import PhraseCorrection, save_correction
    from app.services.music_engine.practice_session_service import curriculum_for_song

    db, owner, _, song = setup()
    song.educational_category = "Transcribed"
    db.commit()
    raw = get_song_notes(song.id, db, owner)["notes"]
    melody = [dict(source_id=n["id"], midi=n["midi"], start=n["start"], end=n["end"]) for n in raw]
    def save(notes):
        return save_correction(song.id, PhraseCorrection(phrase=1, reviewed=True, notes=notes), db, owner)

    bass = dict(source_id=None, hand="LEFT", suggested=True, midi=43, start=0., end=.5)
    for invalid in [melody, melody+[dict(bass, midi=58)], melody+[dict(bass, hand="RIGHT")],
                    melody+[bass, dict(bass, start=.2, midi=50)], melody+[bass, dict(bass, midi=50), dict(bass, midi=52)]]:
        with pytest.raises(HTTPException):
            save(invalid)
    saved = save(melody+[bass, dict(bass, midi=50)])
    score, plan = curriculum_for_song(db, uuid.UUID(saved["song_id"]))
    parts = [level["missions"][0] for level in plan["levels"]]
    assert [m["handMode"] for m in parts] == ["right", "left", "both"]
    assert [[n["midi"] for n in m["expectedEvents"]] for m in parts] == [[60, 61, 64], [43, 50], [43, 50, 60, 61, 64]]
    assert {n["edit_id"] for n in parts[2]["expectedEvents"]} == {n["edit_id"] for n in score.missions[-1]["timedNotes"]}
    assert get_song_notes(song.id, db, owner)["notes"] == raw


def test_recording_draft_becomes_a_checked_learning_program_without_changing_the_draft():
    from app.api.song_notes import make_learning_program
    from app.services.music_engine.practice_session_service import curriculum_for_song

    db, owner, other, song = setup()
    with pytest.raises(HTTPException) as not_a_draft:
        make_learning_program(song.id, db, owner)
    assert not_a_draft.value.status_code == 409
    song.educational_category = "Transcribed"
    db.commit()
    raw = get_song_notes(song.id, db, owner)
    with pytest.raises(HTTPException) as denied:
        make_learning_program(song.id, db, other)
    assert denied.value.status_code == 404

    program = uuid.UUID(make_learning_program(song.id, db, owner)["song_id"])
    copied = get_song_notes(program, db, owner)
    assert [n["midi"] for n in copied["notes"]] == [60, 61, 64] and copied["notes"][0]["confidence"] == 0.3
    assert not copied["phrase_copy"] and curriculum_for_song(db, program)[1]["arrangement_status"] == "unverified"

    notes = [EditedNote(midi=m, start=s, end=s + 0.45) for m, s in ((60, 0), (62, 0.5), (64, 1.0))]
    notes += [EditedNote(midi=48, start=0, end=0.5, hand="LEFT"), EditedNote(midi=50, start=1, end=1.5, hand="LEFT")]
    save_song_notes(program, NotesUpdate(notes=notes, checked=True), db, owner)
    _, plan = curriculum_for_song(db, program)
    assert plan["arrangement_status"] == "validated" and not plan["review_required"]
    assert [[m["handMode"] for m in level["missions"]] for level in plan["levels"]] == [
        ["right", "right"], ["right", "right", "right"], ["left"], ["both"], ["both"]]
    assert [e["midi"] for e in plan["levels"][0]["missions"][-1]["expectedEvents"]] == [60, 62, 64]
    assert make_learning_program(song.id, db, owner)["song_id"] == str(program)  # asking again keeps the corrections
    assert get_song_notes(song.id, db, owner) == raw

    delete_my_song(program, db, owner)
    assert make_learning_program(song.id, db, owner)["song_id"] != str(program)


def test_notes_struck_almost_together_become_one_chord():
    from types import SimpleNamespace
    from app.api.song_notes import _chord_onsets

    notes = [SimpleNamespace(midi_number=m, start_time=s, end_time=e) for m, s, e in (
        (52, 1.02, 2.0), (48, 1.0, 2.02), (55, 1.04, 2.0), (60, 1.2, 1.5), (52, 2.01, 3.0), (48, 2.03, 3.0))]
    # The second 48 keeps its own start: moving it to 2.01 would press the key before it was released at 2.02.
    assert [(n.midi_number, start) for n, start in _chord_onsets(notes)] == [
        (48, 1.0), (52, 1.0), (55, 1.0), (60, 1.2), (52, 2.01), (48, 2.03)]


def test_a_quick_note_beside_a_chord_does_not_break_a_perfect_run():
    from app.services.music_engine.practice_scorer import score_segment

    run = [dict(note=n, onset=t, duration=0.5) for n, t in (
        ("C3", 1.0), ("E3", 1.0), ("G3", 1.0), ("D3", 1.1), ("C3", 2.0), ("F3", 2.0))]
    assert score_segment("a", run, run).accuracy_score == 1.0
    rolled = [dict(run[2], onset=1.0), dict(run[0], onset=1.02), dict(run[1], onset=1.04), *run[3:]]
    assert score_segment("a", rolled, run).accuracy_score == 1.0
