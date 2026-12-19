"""Note editor for a learner's own converted songs: read the draft notes, save a corrected version.

Each save is a new ProcessingJob + Transcription (model "user-edited"), so practice history keeps pointing
at the notes it was scored against and the newest version is what lessons read.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import List, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, model_validator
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
MAX_SECONDS = 60 * 30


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


def _payload(db: Session, song: Song, job: ProcessingJob) -> dict:
    return {
        "song_id": str(song.id), "title": song.title, "bpm": float(song.bpm or 100),
        "source": job.transcription.model_name, "checked": owner_checked(db, song),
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
