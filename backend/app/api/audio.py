"""
Audio upload and management API.

Endpoints:
  POST /api/v1/audio/upload  — Accept audio/MIDI file, validate, store in MinIO, create ProcessingJob
  GET  /api/v1/audio/{id}    — Get audio asset metadata
"""

import uuid
import hashlib
import logging
from io import BytesIO
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, UploadFile, File, Depends, Form, HTTPException, Response, status
from fastapi.responses import StreamingResponse
from minio.error import S3Error
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.deps import get_current_user
from app.models.user import User
from app.models.audio_asset import AudioAsset
from app.models.processing_job import ProcessingJob
from app.models.song import Song
from app.core.enums import AudioSourceType, ProcessingJobStage
from app.schemas.pipeline import AudioUploadResponse, AudioAssetSchema

router = APIRouter(prefix="/api/v1/audio", tags=["Audio"])

# Supported audio formats for piano transcription (V1: piano-only)
SUPPORTED_FORMATS = {
    "wav", "mp3", "flac", "ogg", "m4a",  # audio
    "mid", "midi",                          # MIDI
}

# Magic byte signatures for format validation
FORMAT_SIGNATURES = {
    b"RIFF": "wav",
    b"\xff\xfb": "mp3",
    b"\xff\xf3": "mp3",
    b"\xff\xf2": "mp3",
    b"ID3": "mp3",
    b"fLaC": "flac",
    b"OggS": "ogg",
    b"MThd": "mid",
}

MAX_FILE_SIZE = 100 * 1024 * 1024  # 100 MB
MIN_FILE_SIZE = 1024               # 1 KB
CONTENT_TYPES = {
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "flac": "audio/flac",
    "ogg": "audio/ogg",
    "m4a": "audio/mp4",
    "mid": "audio/midi",
    "midi": "audio/midi",
}


def _detect_format_from_bytes(header: bytes) -> str | None:
    """Detect audio format from file magic bytes."""
    for signature, fmt in FORMAT_SIGNATURES.items():
        if header.startswith(signature):
            return fmt
    # M4A/AAC check (ftyp box)
    if len(header) >= 8 and header[4:8] == b"ftyp":
        return "m4a"
    return None


def _get_extension(filename: str) -> str:
    """Extract lowercase file extension."""
    if "." in filename:
        return filename.rsplit(".", 1)[-1].lower()
    return ""


def _is_deleted(asset: AudioAsset) -> bool:
    return any(
        isinstance(error, dict) and error.get("code") == "DELETED"
        for error in (asset.validation_errors or [])
    )


def _content_type(audio_format: str) -> str:
    return CONTENT_TYPES.get(audio_format, "application/octet-stream")


@router.post(
    "/upload",
    response_model=AudioUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload audio file for transcription",
    description=(
        "Upload a piano audio file (WAV, MP3, FLAC, OGG, M4A) or MIDI file. "
        "The file is validated, stored in MinIO, and a processing pipeline job is created. "
        "V1 scope: piano-only recordings."
    ),
)
async def upload_audio(
    file: UploadFile = File(..., description="Audio or MIDI file to process"),
    song_id: Optional[str] = Form(None, description="Optional ID of the song to attach this source to"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Accept an audio/MIDI upload and start the Melodix processing pipeline.

    Flow:
    1. Read and validate file (size, format via magic bytes)
    2. Compute SHA-256 hash (deduplication + provenance)
    3. Store original file in MinIO: audio/{asset_id}/original.{ext}
    4. Create AudioAsset record
    5. Create ProcessingJob record (status=QUEUED)
    6. Dispatch Celery pipeline task
    7. Return 202 Accepted with job ID for polling
    """
    # ── 1. Read file content ──────────────────────────────────────────────
    content = await file.read(MAX_FILE_SIZE + 1)
    file_size = len(content)

    if file_size < MIN_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File too small ({file_size} bytes). Minimum is {MIN_FILE_SIZE} bytes.",
        )
    if file_size > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File too large ({file_size} bytes). Maximum is {MAX_FILE_SIZE} bytes.",
        )

    # ── 2. Format detection via magic bytes ───────────────────────────────
    header = content[:16]
    detected_format = _detect_format_from_bytes(header)
    extension = _get_extension(file.filename or "unknown")

    if extension and extension not in SUPPORTED_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported audio file extension.",
        )

    # Require content detection for supported formats; do not trust filenames alone.
    audio_format = detected_format

    if audio_format not in SUPPORTED_FORMATS or (
        extension and {extension, audio_format} not in ({"mid", "midi"}, {audio_format})
    ):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="File content does not match a supported audio format.",
        )

    if song_id:
        try:
            song_uuid = uuid.UUID(song_id)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid song ID.") from exc
        # Uploads may only attach to the uploader's own songs, never to shared catalog songs.
        if not db.query(Song).filter(Song.id == song_uuid, Song.created_by == current_user.id).first():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Song not found.")

    # ── 3. Compute SHA-256 hash ───────────────────────────────────────────
    file_hash = hashlib.sha256(content).hexdigest()

    # Check for duplicate uploads
    existing = db.query(AudioAsset).filter(
        AudioAsset.file_hash_sha256 == file_hash,
        AudioAsset.user_id == current_user.id,
    ).first()

    if existing:
        # Return existing asset's processing job instead of re-uploading
        existing_job = db.query(ProcessingJob).filter(
            ProcessingJob.audio_asset_id == existing.id,
        ).order_by(ProcessingJob.created_at.desc()).first()

        if existing_job:
            return AudioUploadResponse(
                audio_asset_id=existing.id,
                processing_job_id=existing_job.id,
                original_filename=existing.original_filename,
                file_hash_sha256=existing.file_hash_sha256,
                file_size_bytes=existing.file_size_bytes,
                format=existing.format,
                message="File already uploaded. Returning existing processing job.",
            )

    # ── 4. Create AudioAsset record ───────────────────────────────────────
    asset_id = uuid.uuid4()
    storage_path = f"audio/{asset_id}/original.{audio_format}"

    audio_asset = AudioAsset(
        id=asset_id,
        user_id=current_user.id,
        source_type=AudioSourceType.USER_UPLOAD.value,
        original_filename=file.filename or "unknown",
        file_hash_sha256=file_hash,
        storage_path=storage_path,
        format=audio_format,
        file_size_bytes=file_size,
        is_valid=False,  # Will be set to True after validation stage
    )
    if song_id:
        try:
            audio_asset.song_id = uuid.UUID(song_id)
        except ValueError:
            pass
            
    db.add(audio_asset)

    # ── 5. Store in MinIO ─────────────────────────────────────────────────
    try:
        from app.storage.minio_service import minio_service
        if minio_service is None:
            raise RuntimeError("Storage service unavailable")
        minio_service.upload_bytes(storage_path, content, content_type=_content_type(audio_format))
    except Exception:
        db.rollback()
        logging.exception("Audio upload failed while storing asset %s", asset_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to store audio file.",
        )

    # ── 6. Create ProcessingJob ───────────────────────────────────────────
    job_id = uuid.uuid4()
    processing_job = ProcessingJob(
        id=job_id,
        audio_asset_id=asset_id,
        user_id=current_user.id,
        status=ProcessingJobStage.QUEUED.value,
        progress_percent=0,
        pipeline_version="1.0.0",
        stage_log=[],
    )
    if song_id:
        try:
            processing_job.song_id = uuid.UUID(song_id)
        except ValueError:
            pass
            
    db.add(processing_job)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        try:
            minio_service.delete(storage_path)
        except Exception:
            logging.exception("Failed to clean up stored audio asset %s", asset_id)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Audio file already exists.") from exc
    except Exception as exc:
        db.rollback()
        try:
            minio_service.delete(storage_path)
        except Exception:
            logging.exception("Failed to clean up stored audio asset %s", asset_id)
        logging.exception("Audio upload database commit failed for asset %s", asset_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to save audio metadata.") from exc

    # ── 7. Dispatch Celery pipeline task ──────────────────────────────────
    try:
        from app.tasks.transcribe_audio import process_audio_pipeline
        process_audio_pipeline.delay(str(job_id))
    except Exception:
        # If Celery is unavailable, job stays QUEUED for retry
        pass

    return AudioUploadResponse(
        audio_asset_id=asset_id,
        processing_job_id=job_id,
        original_filename=file.filename or "unknown",
        file_hash_sha256=file_hash,
        file_size_bytes=file_size,
        format=audio_format,
        message="Upload successful. Processing started.",
    )


@router.get("", response_model=List[AudioAssetSchema], summary="List uploaded audio assets")
async def list_audio_assets(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    assets = db.query(AudioAsset).filter(
        AudioAsset.user_id == current_user.id,
    ).order_by(AudioAsset.created_at.desc()).all()
    # "not-stored" assets only record where a transcription came from; there is no file to play.
    return [asset for asset in assets if not _is_deleted(asset) and asset.storage_path != "not-stored"]


@router.get(
    "/{audio_asset_id}/stream",
    summary="Stream an uploaded audio asset",
)
async def stream_audio_asset(
    audio_asset_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    asset = db.query(AudioAsset).filter(
        AudioAsset.id == audio_asset_id,
        AudioAsset.user_id == current_user.id,
    ).first()
    if not asset or _is_deleted(asset) or asset.storage_path == "not-stored":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio asset not found.")

    try:
        from app.storage.minio_service import minio_service
        if minio_service is None:
            raise RuntimeError("Storage service unavailable")
        content = minio_service.download(asset.storage_path)
    except S3Error as exc:
        if exc.code in {"NoSuchKey", "NoSuchObject", "NoSuchBucket"}:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio asset not found.") from exc
        logging.exception("Audio stream storage failure for asset %s", audio_asset_id)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Audio storage is unavailable.") from exc
    except Exception as exc:
        logging.exception("Audio stream failure for asset %s", audio_asset_id)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Audio storage is unavailable.") from exc

    return StreamingResponse(
        BytesIO(content),
        media_type=_content_type(asset.format),
        headers={
            "Content-Length": str(len(content)),
            "Content-Disposition": "inline",
        },
    )


@router.delete("/{audio_asset_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an uploaded audio asset")
async def delete_audio_asset(
    audio_asset_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    asset = db.query(AudioAsset).filter(
        AudioAsset.id == audio_asset_id,
        AudioAsset.user_id == current_user.id,
    ).first()
    if not asset or _is_deleted(asset):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio asset not found.")

    try:
        from app.storage.minio_service import minio_service
        if minio_service is None:
            raise RuntimeError("Storage service unavailable")
        minio_service.delete(asset.storage_path)
    except S3Error as exc:
        if exc.code in {"NoSuchKey", "NoSuchObject", "NoSuchBucket"}:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio asset not found.") from exc
        logging.exception("Audio delete storage failure for asset %s", audio_asset_id)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Audio storage is unavailable.") from exc
    except Exception as exc:
        logging.exception("Audio delete failure for asset %s", audio_asset_id)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Audio storage is unavailable.") from exc

    asset.is_valid = False
    asset.validation_errors = [{"code": "DELETED", "message": "Audio asset deleted"}]
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        logging.exception("Audio delete metadata update failed for asset %s", audio_asset_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to delete audio metadata.") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{audio_asset_id}",
    response_model=AudioAssetSchema,
    summary="Get audio asset metadata",
)
async def get_audio_asset(
    audio_asset_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve metadata for an uploaded audio asset."""
    asset = db.query(AudioAsset).filter(
        AudioAsset.id == audio_asset_id,
        AudioAsset.user_id == current_user.id,
    ).first()

    if not asset or _is_deleted(asset):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio asset not found.",
        )

    return asset
