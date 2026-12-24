"""Note editor for a learner's own converted songs: read the draft notes, save a corrected version.

A recording phrase becomes a separate private score. Other conversions keep versioned
ProcessingJob + Transcription saves so previous practice results keep their source.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import List, Literal, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, StrictBool, model_validator
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.processing_job import ProcessingJob, ProcessingJobStage
from app.models.song import Song
from app.models.transcription import Transcription
from app.models.transcription_note import TranscriptionNote
from app.models.user import User

router = APIRouter(prefix="/api/v1/songs", tags=["Song notes"])

EDITED_MODEL = "user-edited"
MAX_NOTES = 5000
PROGRAM = "Learning program"  # Song.educational_category of an editable whole-song copy of a recording draft
MAX_SECONDS = 60 * 30
CHORD_SPREAD = 0.05  # seconds


class EditedNote(BaseModel):
    midi: int = Field(ge=21, le=108)
    start: float = Field(ge=0, le=MAX_SECONDS)
    end: float = Field(gt=0, le=MAX_SECONDS + 60)
    hand: Literal["RIGHT", "LEFT"] = "RIGHT"

    @model_validator(mode="after")
    def check_times(self):
        if not (math.isfinite(self.start) and math.isfinite(self.end)) or self.end - self.start < 0.02:
            raise ValueError("Each note must end at least 20 ms after it starts.")
        return self


class NotesUpdate(BaseModel):
    notes: List[EditedNote] = Field(min_length=1, max_length=MAX_NOTES)
    checked: bool = False


def latest_job(db: Session, song: Song) -> Optional[ProcessingJob]:
    """The job lessons read notes from (same rule as practice_session_service._get_song_notes)."""
    job = (db.query(ProcessingJob).filter(ProcessingJob.song_id == song.id)
           .order_by(ProcessingJob.created_at.desc()).first())
    return job if job and job.transcription and job.transcription.notes else None


def owner_checked(db: Session, song: Song) -> bool:
    """The owner corrected this private song's notes and said they are right, so it can be practised and scored."""
    job = latest_job(db, song)
    return (not song.is_public and job is not None and job.transcription.model_name == EDITED_MODEL
            and any(isinstance(entry, dict) and entry.get("checked") for entry in job.stage_log or []))


def _own_song(db: Session, song_id: UUID, user: User) -> tuple[Song, ProcessingJob]:
    song = db.query(Song).filter(Song.id == song_id, Song.deleted_at.is_(None)).first()
    # Only the person who converted a private song may edit it; public catalog songs are checked arrangements.
    if not song or song.is_public or song.created_by != user.id:
        raise HTTPException(status_code=404, detail="Song not found")
    job = latest_job(db, song)
    if job is None:
        raise HTTPException(status_code=404, detail="This song has no notes to edit yet.")
    return song, job


def recording_draft(song: Song) -> bool:
    return song.source_type == "AUDIO" and song.educational_category == "Transcribed"


def _payload(db: Session, song: Song, job: ProcessingJob) -> dict:
    return {
        "song_id": str(song.id), "title": song.title, "bpm": float(song.bpm or 100),
        "source": job.transcription.model_name, "checked": owner_checked(db, song),
        "phrase_copy": recording_draft(song),
        "notes": [{"id": n.id, "midi": n.midi_number, "start": n.start_time, "end": n.end_time,
                   "hand": n.hand if n.hand in ("RIGHT", "LEFT") else ("LEFT" if n.midi_number < 60 else "RIGHT"),
                   "confidence": n.confidence}
                  for n in sorted(job.transcription.notes, key=lambda n: (n.start_time, n.midi_number))
                  if n.validation_action != "DISCARD"],
    }


@router.get("/{song_id}/notes")
def get_song_notes(song_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    song, job = _own_song(db, song_id, current_user)
    return _payload(db, song, job)


@router.put("/{song_id}/notes")
def save_song_notes(song_id: UUID, update: NotesUpdate, db: Session = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    from app.models.difficulty_variant import DifficultyVariant
    from app.services.music_engine.learnable import store_learnable_levels
    from app.services.music_engine.transcription_service import midi_to_note_name

    song, previous = _own_song(db, song_id, current_user)
    if recording_draft(song):
        raise HTTPException(409, "Save a private phrase copy to preserve the recording draft.")
    had_levels = db.query(DifficultyVariant.id).filter_by(transcription_id=previous.transcription.id).first() is not None
    now = datetime.now(timezone.utc)
    job = ProcessingJob(
        audio_asset_id=previous.audio_asset_id, user_id=current_user.id, song_id=song.id,
        status=ProcessingJobStage.COMPLETED.value, progress_percent=100, pipeline_version="edited-1",
        stage_log=[{"stage": "edited", "checked": update.checked, "from_transcription": str(previous.transcription.id)}],
        started_at=now, completed_at=now, created_at=now,
    )
    db.add(job)
    db.flush()
    notes = sorted(update.notes, key=lambda n: (n.start, n.midi))
    transcription = Transcription(
        processing_job_id=job.id, audio_asset_id=previous.audio_asset_id, song_id=song.id,
        model_name=EDITED_MODEL, model_version="1", note_count=len(notes),
        duration_seconds=round(max(n.end for n in notes), 3),
    )
    db.add(transcription)
    db.flush()
    beat = 60.0 / float(song.bpm or 100)
    for index, note in enumerate(notes):
        beats = note.start / beat
        db.add(TranscriptionNote(
            transcription_id=transcription.id, sequence_index=index, midi_number=note.midi,
            note_name=midi_to_note_name(note.midi), start_time=round(note.start, 6), end_time=round(note.end, 6),
            duration=round(note.end - note.start, 6), velocity=80, confidence=1.0, is_validated=update.checked,
            validation_action="KEEP", validation_reason="Edited by the song's owner", hand=note.hand,
            # shortcut: assumes 4/4 with beat 1 at time 0, like save_transcribed_melody.
            measure_number=int(beats // 4) + 1, beat_position=round(beats % 4 + 1, 3),
        ))
    db.flush()
    db.expire(transcription, ["notes"])
    if had_levels:
        store_learnable_levels(db, transcription, song.bpm)
    song.duration = int(round(max(n.end for n in notes)))
    db.commit()
    db.refresh(job)
    return _payload(db, song, job)


@router.delete("/{song_id}/mine", status_code=204)
def delete_my_song(song_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """The owner removes a song they converted. It disappears everywhere; saved practice history stays linked to it."""
    from app.models.audio_asset import AudioAsset

    song = db.query(Song).filter(Song.id == song_id, Song.deleted_at.is_(None)).first()
    if not song or song.is_public or song.created_by != current_user.id:
        raise HTTPException(status_code=404, detail="Song not found")
    song.deleted_at = datetime.now(timezone.utc)
    # Converted recordings are not kept on disk ("not-stored"), so only their records need marking.
    for asset in db.query(AudioAsset).filter(AudioAsset.song_id == song.id, AudioAsset.user_id == current_user.id,
                                             AudioAsset.storage_path == "not-stored"):
        asset.is_valid = False
        asset.validation_errors = [{"code": "DELETED", "message": "Song deleted by its owner"}]
    db.commit()
    return Response(status_code=204)


def _chord_onsets(notes: list) -> list[tuple[TranscriptionNote, float]]:
    """Give notes struck within CHORD_SPREAD one shared start: lessons and scoring read a chord as equal starts."""
    result, attack, ends = [], None, {}
    for note in sorted(notes, key=lambda n: (n.start_time, n.midi_number)):
        if attack is None or note.start_time - attack > CHORD_SPREAD:
            attack = note.start_time
        # Moving a repeated key earlier must not make it overlap its previous press.
        start = attack if ends.get(note.midi_number, 0) <= attack else note.start_time
        ends[note.midi_number] = note.end_time
        result.append((note, start))
    return sorted(result, key=lambda pair: (pair[1], pair[0].midi_number))


@router.post("/{song_id}/program")
def make_learning_program(song_id: UUID, db: Session = Depends(get_db),
                          current_user: User = Depends(get_current_user)):
    """Copy a whole recording draft into a private song the owner can correct, check and then learn in stages.

    The draft itself never changes. Asking again returns the same copy, with its corrections.
    """
    draft, source = _own_song(db, song_id, current_user)
    if not recording_draft(draft):
        raise HTTPException(409, "This song already has its own learning stages.")
    copies = db.query(ProcessingJob).join(Song, Song.id == ProcessingJob.song_id).filter(
        ProcessingJob.audio_asset_id == source.audio_asset_id, ProcessingJob.pipeline_version == "program-1",
        Song.created_by == current_user.id, Song.deleted_at.is_(None))
    for copy in copies:
        if copy.stage_log[0]["from_transcription"] == str(source.transcription.id):
            return {"song_id": str(copy.song_id)}

    kept = [n for n in source.transcription.notes if n.validation_action != "DISCARD"]
    if not kept:
        raise HTTPException(422, "This recording has no notes to learn.")
    now = datetime.now(timezone.utc)
    song = Song(title=f"{draft.title[:230]} · Learning program", composer=draft.composer, difficulty=draft.difficulty,
                bpm=draft.bpm, duration=draft.duration, source_type="AUDIO", educational_category=PROGRAM, missions=[],
                created_by=current_user.id, is_public=False)
    db.add(song)
    db.flush()
    job = ProcessingJob(
        audio_asset_id=source.audio_asset_id, user_id=current_user.id, song_id=song.id,
        status=ProcessingJobStage.COMPLETED.value, progress_percent=100, pipeline_version="program-1",
        stage_log=[{"stage": "program", "from_transcription": str(source.transcription.id)}],
        started_at=now, completed_at=now, created_at=now,
    )
    db.add(job)
    db.flush()
    transcription = Transcription(
        processing_job_id=job.id, audio_asset_id=source.audio_asset_id, song_id=song.id,
        model_name=source.transcription.model_name, model_version=source.transcription.model_version,
        note_count=len(kept), duration_seconds=source.transcription.duration_seconds,
    )
    db.add(transcription)
    db.flush()
    db.add_all(TranscriptionNote(
        transcription_id=transcription.id, sequence_index=index, start_time=start,
        duration=round(note.end_time - start, 6), **{column: getattr(note, column) for column in (
            "midi_number", "note_name", "end_time", "velocity", "confidence", "hand", "measure_number", "beat_position")},
    ) for index, (note, start) in enumerate(_chord_onsets(kept)))
    db.commit()
    return {"song_id": str(song.id)}


class PhraseNote(EditedNote, extra="forbid"):
    source_id: int | None = Field(strict=True, gt=0)
    suggested: StrictBool = False


class PhraseCorrection(BaseModel, extra="forbid"):
    reviewed: StrictBool
    phrase: int = Field(strict=True, ge=1)
    notes: list[PhraseNote] = Field(min_length=1, max_length=24)


@router.post("/{song_id}/corrections")
def save_correction(song_id: UUID, payload: PhraseCorrection, db: Session = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    from app.services.music_engine.converters.mission_builder import MissionBuilder
    from app.services.music_engine.importers.validator import ImportValidator
    from app.services.music_engine.transcription_service import midi_to_note_name

    source, job = _own_song(db, song_id, current_user)
    if not recording_draft(source):
        raise HTTPException(404, "Recording draft not found.")
    if not payload.reviewed:
        raise HTTPException(422, "Review this phrase before saving.")
    events = _payload(db, source, job)["notes"]
    # Match Studio's eight-attack window without splitting chords at its boundary.
    attacks = list(dict.fromkeys(e["start"] for e in events))
    start = (payload.phrase - 1) * 8
    window = attacks[start:start+8]
    originals = {e["id"]: e for e in events if e["start"] in window}
    if not originals:
        raise HTTPException(422, "This phrase does not exist.")
    bpm = source.bpm
    if not bpm or not 30 <= bpm <= 240:
        raise HTTPException(422, "This draft needs a tempo between 30 and 240 BPM.")
    melody = [n for n in payload.notes if n.hand == "RIGHT"]
    if not melody:
        raise HTTPException(422, "Keep at least one right-hand melody note.")
    bass = [n for n in payload.notes if n.suggested]
    if bass:
        starts = sorted(set(n.start for n in bass))
        ceiling = min(55, min(n.midi for n in melody) - 1)
        if (len(bass) > 8 or len(starts) > 4 or any(sum(n.start == t for n in bass) > 2 for t in starts)
                or any(b-a < 120/bpm - 1e-6 for a, b in zip(starts, starts[1:]))
                or any(n.source_id or n.hand != "LEFT" or not 36 <= n.midi <= ceiling for n in bass)):
            raise HTTPException(422, "Keep up to four sparse left-hand roots or fifths below the melody.")
    seen = set()
    notes = []
    ends = {}
    for n in sorted(payload.notes, key=lambda n: (n.start, n.midi)):
        if n.source_id is not None:
            if n.source_id not in originals or n.source_id in seen:
                raise HTTPException(422, "A note is duplicated or belongs to another phrase.")
            seen.add(n.source_id)
        if n.end > 30 or n.end - n.start > 10:
            raise HTTPException(422, "Keep notes within 30 seconds and holds within 10 seconds.")
        if n.start < ends.get(n.midi, 0) - 1e-6:
            raise HTTPException(422, "Release a pitch before playing it again.")
        ends[n.midi] = n.end
        beat = n.start * bpm / 60
        notes.append(dict(note=midi_to_note_name(n.midi), midi=n.midi, beat=beat, duration=(n.end-n.start)*bpm/60,
                          measure=int(beat // 4), hand=n.hand, source_note_id=n.source_id, suggested=n.suggested,
                          edit_id=f"s{n.source_id}" if n.source_id else str(uuid4())))
    before = sorted((n["midi"], round(n["start"]-window[0], 6), round(n["end"]-window[0], 6), n["hand"])
                    for n in originals.values())
    after = sorted((n.midi, round(n.start, 6), round(n.end, 6), n.hand) for n in payload.notes)
    if before == after:
        raise HTTPException(422, "Make a correction before saving a practice copy.")
    parsed = dict(title=f"{source.title[:205]} · Edited phrase {payload.phrase}", bpm=bpm, notes=notes,
                  time_signature="4/4", key_signature=source.key_signature or "C Major")
    errors = ImportValidator.validate(parsed)
    if errors:
        raise HTTPException(422, errors[0])
    missions = MissionBuilder.generate_missions(parsed)
    missions[-1]["correction"] = dict(song_id=str(song_id), phrase=payload.phrase, origin=window[0],
                                      source_note_ids=list(originals), transcription_id=str(job.transcription.id))
    # Persist a new private timed MIDI arrangement. Never update the audio job or its notes.
    song = Song(title=parsed["title"], composer="Personal arrangement", bpm=bpm, difficulty="Level 1",
                source_type="MIDI", educational_category="Imported", missions=missions,
                created_by=current_user.id, is_public=False)
    db.add(song)
    db.commit()
    return {"song_id": str(song.id)}
