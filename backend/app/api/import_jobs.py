"""Background song conversion: the upload returns at once and the page polls the job for its status.

Conversions run one at a time on a worker thread inside the app process (no extra server). Each job runs the
same code as POST /api/v1/import/audio, so both paths make identical songs. Job status lives in memory: a
server restart (including --reload) ends running jobs, and their status then reads "interrupted".
"""
from __future__ import annotations

import asyncio
import inspect
import io
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from starlette.datastructures import Headers, UploadFile as StarletteUploadFile

from app.api.deps import get_current_user
from app.models.user import User

router = APIRouter(prefix="/api/v1/import/jobs", tags=["import"])

AUDIO_FORMATS = {"mp3", "wav", "flac", "ogg", "m4a"}
KEEP_FINISHED = 20  # finished jobs remembered per user


@dataclass
class ConversionJob:
    id: str
    user_id: str
    filename: str
    piano: bool
    status: str = "queued"  # queued | converting | completed | failed
    created: float = field(default_factory=time.time)
    started: Optional[float] = None
    finished: Optional[float] = None
    song_id: Optional[str] = None
    error: Optional[str] = None


_jobs: dict[str, ConversionJob] = {}
_lock = threading.Lock()
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="melodix-convert")


def _session():
    from app.core.database import SessionLocal  # read at call time so tests can point it at their own database
    return SessionLocal()


def _convert(job_id: str, content: bytes) -> None:
    """Worker: run the synchronous import on its own event loop and database session."""
    from app.api.import_song import import_audio

    job = _jobs[job_id]
    with _lock:
        job.status, job.started = "converting", time.time()
    db = _session()
    try:
        user = db.get(User, uuid.UUID(job.user_id))
        upload = StarletteUploadFile(file=io.BytesIO(content), filename=job.filename,
                                     headers=Headers({"content-type": "application/octet-stream"}))
        kwargs = {"file": upload, "db": db, "current_user": user}
        if "piano" in inspect.signature(import_audio).parameters:
            kwargs["piano"] = job.piano
        result = asyncio.run(import_audio(**kwargs))
        with _lock:
            job.status, job.song_id = "completed", str(result.song_id)
    except HTTPException as exc:
        with _lock:
            job.status, job.error = "failed", str(exc.detail)
    except Exception:  # the import already logs its own failures
        with _lock:
            job.status, job.error = "failed", "Could not read notes from this recording."
    finally:
        db.close()
        with _lock:
            job.finished = time.time()


def _public(job: ConversionJob) -> dict:
    with _lock:
        waiting = [j for j in _jobs.values() if j.status == "queued" and j.created < job.created]
        now = time.time()
        return {
            "job_id": job.id, "filename": job.filename, "piano": job.piano, "status": job.status,
            "songs_ahead": len(waiting) + sum(1 for j in _jobs.values() if j.status == "converting")
            if job.status == "queued" else 0,
            "seconds": round((job.finished or now) - (job.started or job.created)),
            "song_id": job.song_id, "error": job.error,
        }


def _forget_old(user_id: str) -> None:
    finished = sorted((j for j in _jobs.values() if j.user_id == user_id and j.finished), key=lambda j: j.finished)
    for job in finished[:-KEEP_FINISHED]:
        _jobs.pop(job.id, None)


@router.post("", status_code=202)
async def start_conversion(piano: bool = False, file: UploadFile = File(...),
                           current_user: User = Depends(get_current_user)):
    """Check the upload now (size and format), then convert it in the background."""
    from app.api.audio import _detect_format_from_bytes
    from app.api.import_song import MAX_AUDIO_BYTES, _read_upload_file

    content = await _read_upload_file(file, MAX_AUDIO_BYTES)
    if _detect_format_from_bytes(content[:16]) not in AUDIO_FORMATS:
        raise HTTPException(status_code=415, detail="Upload an MP3, WAV, FLAC, OGG or M4A recording.")
    job = ConversionJob(id=str(uuid.uuid4()), user_id=str(current_user.id),
                        filename=(file.filename or "recording")[:255], piano=piano)
    with _lock:
        _forget_old(job.user_id)
        _jobs[job.id] = job
    _executor.submit(_convert, job.id, content)
    return _public(job)


@router.get("")
def list_conversions(current_user: User = Depends(get_current_user)):
    """This user's conversions, newest first, so a page opened later can show them."""
    with _lock:
        mine = sorted((j for j in _jobs.values() if j.user_id == str(current_user.id)), key=lambda j: -j.created)
    return [_public(job) for job in mine]


@router.get("/{job_id}")
def get_conversion(job_id: str, current_user: User = Depends(get_current_user)):
    job = _jobs.get(job_id)
    if job is None or job.user_id != str(current_user.id):
        # Unknown ids include jobs from before a server restart.
        raise HTTPException(status_code=404, detail="This conversion was interrupted. Upload the recording again.")
    return _public(job)
