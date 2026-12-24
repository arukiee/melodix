import hashlib
import importlib.util
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from datetime import datetime, timezone

from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session
from fastapi import Depends

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.audio_asset import AudioAsset
from app.models.processing_job import ProcessingJob, ProcessingJobStage
from app.models.song import Song
from app.models.transcription import Transcription
from app.models.transcription_note import TranscriptionNote
from app.models.user import User
from app.schemas.import_schema import (
    ImportPreviewResponse, ImportCommitResponse, ChordInfo, MissionInfo
)
from app.services.music_engine.importers.validator import ImportValidator
from app.services.music_engine.importers.musicxml_importer import MusicXMLImporter
from app.services.music_engine.importers.midi_importer import MIDIImporter
from app.services.music_engine.importers.chord_sheet_importer import ChordSheetImporter
from app.services.music_engine.importers.chord_extractor import ChordExtractor
from app.services.music_engine.converters.timeline_builder import TimelineBuilder
from app.services.music_engine.converters.mission_builder import MissionBuilder

logger = logging.getLogger("melodix.import")

router = APIRouter(prefix="/api/v1/import", tags=["import"])

# Constants
MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_EXTENSIONS = {".xml", ".musicxml", ".mid", ".midi", ".ug", ".txt"}


def _validate_upload(file_bytes: bytes, filename: str):
    """Validates file size and extension before pipeline processing."""
    normalized_name = filename.lower()

    # Extension check
    ext = ""
    if "." in normalized_name:
        ext = "." + normalized_name.rsplit(".", 1)[-1]
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type: '{ext}'. Accepted: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )

    # Size check
    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        size_mb = len(file_bytes) / (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"File too large ({size_mb:.1f} MB). Maximum allowed: 5 MB."
        )

    # Empty file check
    if len(file_bytes) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")


async def _read_upload_file(file: UploadFile, max_bytes: int = MAX_FILE_SIZE_BYTES) -> bytes:
    """Read a file in bounded chunks and reject oversize uploads before processing."""
    chunks: list[bytes] = []
    total_size = 0
    while True:
        chunk = await file.read(64 * 1024)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"File too large ({total_size / (1024 * 1024):.1f} MB). "
                       f"Maximum allowed: {max_bytes // (1024 * 1024)} MB."
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _run_pipeline(file_bytes: bytes, filename: str):
    """Runs the full import pipeline and returns the normalized result."""
    normalized_name = filename.lower()

    # 1. Choose importer based on extension
    if normalized_name.endswith(".mid") or normalized_name.endswith(".midi"):
        importer = MIDIImporter()
    elif normalized_name.endswith(".ug") or normalized_name.endswith(".txt"):
        importer = ChordSheetImporter()
    else:
        importer = MusicXMLImporter()

    parsed = importer.parse(file_bytes)

    if isinstance(importer, MIDIImporter):
        parsed["title"] = Path(filename).stem[:200]

    # 2. Validate
    warnings = ImportValidator.validate(parsed)

    # 3. Extract chords
    chords = ChordExtractor.extract_chords(parsed.get("notes", []))

    # 4. Build timeline
    expected_events = TimelineBuilder.build_expected_events(parsed)

    # 5. Generate missions
    missions = MissionBuilder.generate_missions(parsed)

    # 6. Count measures
    notes = parsed.get("notes", [])
    measure_count = max((n.get("measure", 0) for n in notes), default=0) + 1 if notes else 0

    return parsed, warnings, chords, expected_events, missions, measure_count


@router.post(
    "/preview",
    response_model=ImportPreviewResponse,
    summary="Preview a MusicXML or MIDI import",
    description="Uploads a MusicXML or MIDI file, runs the full import pipeline "
                "(validation, parsing, chord extraction, timeline building, mission generation), "
                "and returns a preview without persisting to the database.",
    responses={
        400: {"description": "File is empty or could not be parsed."},
        413: {"description": "File exceeds maximum size (5 MB)."},
        415: {"description": "Unsupported file type."},
    }
)
async def preview_import(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    file_bytes = await _read_upload_file(file)
    filename = file.filename or "upload.xml"

    _validate_upload(file_bytes, filename)

    try:
        parsed, warnings, chords, expected_events, missions, measure_count = _run_pipeline(
            file_bytes, filename
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Import preview failed", exc_info=e)
        raise HTTPException(status_code=400, detail="Failed to parse file.")

    return ImportPreviewResponse(
        title=parsed.get("title", "Unknown"),
        composer=parsed.get("composer", "Unknown"),
        key_signature=parsed.get("key_signature", "C Major"),
        time_signature=parsed.get("time_signature", "4/4"),
        bpm=parsed.get("bpm", 60),
        measure_count=measure_count,
        note_count=len(parsed.get("notes", [])),
        detected_chords=[
            ChordInfo(measure=c["measure"], pitches=c["pitches"], detected_chord=c["detected_chord"])
            for c in chords
        ],
        generated_missions=[
            MissionInfo(
                id=m["id"], title=m["title"], type=m["type"],
                bpm=m["bpm"], learningGoal=m["learningGoal"],
                xpReward=m["xpReward"],
                expectedNotes=m.get("expectedNotes", [])
            )
            for m in missions
        ],
        sections=parsed.get("sections", []),
        steps=parsed.get("steps", []),
        adaptive_thresholds=parsed.get("adaptive_thresholds", {}),
        validation_warnings=warnings,
        notes=parsed.get("notes", [])
    )


@router.post(
    "/commit",
    response_model=ImportCommitResponse,
    summary="Commit an imported song to the database",
    description="Uploads a MusicXML or MIDI file, runs the full import pipeline, "
                "and persists the normalized song to PostgreSQL. Blocks commit if "
                "critical validation errors are detected. Updates existing songs "
                "if title and composer match.",
    responses={
        400: {"description": "File is empty, corrupt, or has critical validation errors."},
        413: {"description": "File exceeds maximum size (5 MB)."},
        415: {"description": "Unsupported file type."},
    }
)
async def commit_import(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    file_bytes = await _read_upload_file(file)
    filename = file.filename or "upload.xml"

    _validate_upload(file_bytes, filename)

    try:
        parsed, warnings, chords, expected_events, missions, measure_count = _run_pipeline(
            file_bytes, filename
        )
    except HTTPException:
        raise
    except Exception:
        logger.error("Import commit failed", exc_info=True)
        raise HTTPException(status_code=400, detail="Failed to parse file.")

    # Block commit if there are critical validation errors
    critical = [w for w in warnings if "no parsed notes" in w.lower()]
    if critical:
        return ImportCommitResponse(
            success=False, message=f"Import blocked: {'; '.join(critical)}"
        )

    title = parsed.get("title") or file.filename or "Imported Song"
    composer = parsed.get("composer") or "Unknown"

    source_type = "MIDI" if filename.lower().endswith((".mid", ".midi")) else None
    # Check for existing song
    # Only the importer's own copy is updated; imports never overwrite catalog songs.
    existing = db.query(Song).filter(
        Song.title == title,
        Song.educational_category == "Imported",
        Song.composer == composer,
        Song.created_by == current_user.id,
    ).first()

    if existing and any(m.get("correction") for m in existing.missions or []):
        raise HTTPException(409, "Choose a different name to keep your reviewed arrangement.")
    if existing:
        try:
            if source_type:
                existing.source_type = source_type
            existing.bpm = parsed.get("bpm", 60)
            existing.key_signature = parsed.get("key_signature")
            existing.time_signature = parsed.get("time_signature")
            existing.missions = missions
            existing.sections = parsed.get("sections", [])
            existing.steps = parsed.get("steps", [])
            existing.adaptive_thresholds = parsed.get("adaptive_thresholds", {})
            db.commit()
        except Exception:
            db.rollback()
            raise
        return ImportCommitResponse(
            success=True, song_id=str(existing.id),
            message=f"Updated existing song: {title}"
        )

    new_song = Song(
        title=title,
        composer=composer,
        difficulty="Level 1",
        bpm=parsed.get("bpm", 60),
        key_signature=parsed.get("key_signature"),
        time_signature=parsed.get("time_signature"),
        source_type=source_type, educational_category="Imported",
        learning_objectives=[],
        skills_required=[],
        skills_reinforced=[],
        prerequisite_lesson_slugs=[],
        missions=missions,
        sections=parsed.get("sections", []),
        steps=parsed.get("steps", []),
        adaptive_thresholds=parsed.get("adaptive_thresholds", {}),
        is_public=False,
        created_by=current_user.id,
    )
    db.add(new_song)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(new_song)

    return ImportCommitResponse(
        success=True, song_id=str(new_song.id),
        message=f"Successfully imported: {title}"
    )


MAX_AUDIO_BYTES = 25 * 1024 * 1024  # about 3 minutes of MP3; transcription runs in the request


# Demucs output per recording, keyed by its SHA-256, so converting the same audio again skips separation.
STEM_CACHE_DIR = Path(__file__).resolve().parents[2] / ".cache" / "stems"


def _stem_cache_copy(audio_path: str) -> Path:
    """Path of this recording inside its hash folder; separate_stems keeps the stems next to it."""
    data = Path(audio_path).read_bytes()
    folder = STEM_CACHE_DIR / hashlib.sha256(data).hexdigest()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ("audio" + Path(audio_path).suffix)
    if not target.exists():
        target.write_bytes(data)
    return target


def _vocal_tracking_available() -> bool:
    """True when _transcribe_melody takes the Demucs + torchcrepe vocal path instead of Basic Pitch."""
    return bool(importlib.util.find_spec("demucs") and importlib.util.find_spec("torchcrepe"))


LEAD_VERSION = "lead-2.1"


def _transcribe_melody(audio_path: str, filename: str, piano: bool = False) -> tuple[list, float]:
    """Extract one preview lead from a mix, or keep polyphony for piano-only uploads.

    Returns cleaned (start, end, pitch, velocity, confidence) events and the detected BPM.
    """
    import librosa
    import numpy as np
    from app.services.music_engine.melody_processor import _tempo_grid, clean_melody_events
    from app.services.music_engine.source_separator import choose_stem, separate_audio
    from app.services.music_engine.transcription_service import TranscriptionService

    separated_dir = None
    path = audio_path
    try:
        if not piano and _vocal_tracking_available():
            # Use a separate tracker when Demucs finds no dominant vocal.
            from app.services.music_engine.melody_extractor import (
                pitch_curve_to_notes, select_melody_stem, separate_stems, track_instrumental_lead, track_melody,
            )
            from app.services.music_engine.melody_processor import (
                fit_piano_range, hold_until_next_note, quantize_to_beats, snap_to_key, split_at_loudness_dips,
            )

            stems = separate_stems(_stem_cache_copy(audio_path))
            stem_path, stem, _ = select_melody_stem(stems)
            curve = track_instrumental_lead(stem_path) if stem == "other" else track_melody(stem_path)
            # A gap over 30 ms is a new syllable, so it stays a new note; pitch steps are never merged.
            notes = [
                (n["onset"], n["onset"] + n["duration"], n["midi"], n["velocity"], n["velocity"] / 127)
                for n in pitch_curve_to_notes(curve, max_gap=0.03, max_semitone_diff=0)
            ]
            if stem == "other":
                # Preserve measured rests and register. Tempo describes the mix, not a snapping grid.
                y, sr = librosa.load(audio_path, sr=22050, mono=True)
                return notes, round(15 / _tempo_grid(y, sr))
            # The same pitch sung twice shows as one long note; cut it where the voice dips between syllables.
            vocal, vocal_rate = librosa.load(str(stem_path), sr=22050, mono=True)
            loudness = librosa.feature.rms(y=vocal, frame_length=512, hop_length=256)[0]  # short window so syllable gaps show
            notes = split_at_loudness_dips(notes, loudness, librosa.frames_to_time(np.arange(len(loudness)), sr=vocal_rate, hop_length=256))
            # Beats come from the full mix: drums and bass carry the pulse, the voice does not.
            y, sample_rate = librosa.load(audio_path, sr=22050, mono=True)
            tempo, beats = librosa.beat.beat_track(y=y, sr=sample_rate, units="time")
            melody = snap_to_key(quantize_to_beats(notes, beats))
            # Gaps under half a beat are breaths between syllables, not rests, so the notes keep their real lengths.
            half_beat = float(np.median(np.diff(beats))) / 2 if len(beats) > 1 else 0.25
            # A transcription preview must retain the singer's octave across the full piano.
            melody = fit_piano_range(hold_until_next_note(sorted(melody), half_beat), low=21, high=108)
            bpm = round(60.0 / float(np.median(np.diff(beats)))) if len(beats) > 1 else round(float(np.asarray(tempo).reshape(-1)[0]))
            return melody, bpm
        else:
            if not piano and importlib.util.find_spec("demucs"):
                separated_dir = tempfile.mkdtemp(prefix="melodix-stems-")
                path = separate_audio(audio_path, separated_dir, choose_stem(filename))
            from basic_pitch.inference import predict

            # Same tuned thresholds as the Celery pipeline (TranscriptionService.transcribe).
            model_output, _, note_events = predict(
                path, onset_threshold=0.50, frame_threshold=0.30, minimum_note_length=50.0,
                minimum_frequency=27.5 if piano else 80.0, maximum_frequency=4186.1 if piano else 3000.0,
            )
            notes = TranscriptionService()._compute_note_confidence(note_events, model_output)
        if piano:
            # Basic Pitch gives amplitudes in [0, 1]. Preserve concurrent attacks and releases.
            melody = sorted((a, b, p, max(1, round(127 * float(event[3]))), c)
                            for (a, b, p, _, c), event in zip(notes, note_events) if b > a)
        else:
            melody = clean_melody_events(notes, path)
        y, sample_rate = librosa.load(path, sr=22050, mono=True)
        bpm = round(15.0 / _tempo_grid(y, sample_rate))  # grid is one sixteenth note
        return melody, bpm
    finally:
        if separated_dir:
            shutil.rmtree(separated_dir, ignore_errors=True)


def save_transcribed_melody(
    db: Session, song: Song, user_id, melody: list, *, original_filename: str, file_hash: str,
    audio_format: str, file_size_bytes: int, source_type: str, piano: bool = False, lead_only: bool = False,
):
    """Store a transcribed melody as a COMPLETED job + transcription on `song` and commit.

    Returns the ProcessingJob id.
    """
    from app.services.music_engine.transcription_service import midi_to_note_name

    # The practice curriculum reads timed notes from the song's latest transcription
    # (practice_session_service._get_song_notes), so store them there.
    # Converting the same recording again (hashes are unique) reuses its asset and adds a newer job.
    # shortcut: a second user with the same file still hits the unique hash; scope hashes per user if that matters.
    asset = db.query(AudioAsset).filter(AudioAsset.file_hash_sha256 == file_hash,
                                        AudioAsset.user_id == user_id).first()
    if asset is None:
        asset = AudioAsset(
            user_id=user_id, song_id=song.id, source_type=source_type,
            original_filename=original_filename[:512], file_hash_sha256=file_hash,
            storage_path="not-stored", format=audio_format, file_size_bytes=file_size_bytes, is_valid=True,
        )
        db.add(asset)
        db.flush()
    now = datetime.now(timezone.utc)
    job = ProcessingJob(
        audio_asset_id=asset.id, user_id=user_id, song_id=song.id,
        status=ProcessingJobStage.COMPLETED.value, progress_percent=100, pipeline_version="piano-1.0" if piano else LEAD_VERSION if lead_only else "sync-1.0",
        stage_log=[], started_at=now, completed_at=now,
    )
    db.add(job)
    db.flush()
    transcription = Transcription(
        processing_job_id=job.id, audio_asset_id=asset.id, song_id=song.id,
        model_name="basic-pitch" if piano else "demucs+auto-lead" if _vocal_tracking_available() else "basic-pitch+melody", model_version="0.4", note_count=len(melody),
        duration_seconds=round(max(event[1] for event in melody), 3),
    )
    db.add(transcription)
    db.flush()
    beat_seconds = 60.0 / float(song.bpm) if song.bpm else None
    for index, (start, end, pitch, velocity, confidence) in enumerate(melody):
        # shortcut: assumes 4/4 with beat 1 at time 0; use detected downbeats once the pipeline has them.
        beats = float(start) / beat_seconds if beat_seconds else None
        db.add(TranscriptionNote(
            transcription_id=transcription.id, sequence_index=index, midi_number=int(pitch),
            note_name=midi_to_note_name(int(pitch)), start_time=round(float(start), 6),
            end_time=round(float(end), 6), duration=round(float(end) - float(start), 6),
            velocity=min(127, max(0, int(velocity))), confidence=round(float(confidence), 4),
            hand="LEFT" if not lead_only and int(pitch) < 60 else "RIGHT",
            measure_number=None if beats is None else int(beats // 4) + 1,
            beat_position=None if beats is None else round(beats % 4 + 1, 3),
        ))
    from app.services.music_engine.learnable import store_learnable_levels

    db.flush()
    db.expire(transcription, ["notes"])
    if not piano and not lead_only:
        store_learnable_levels(db, transcription, song.bpm)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return job.id



@router.post(
    "/audio",
    response_model=ImportCommitResponse,
    summary="Turn a song recording into a playable piano melody",
    description="Private, unverified preview. Set piano=true for polyphonic piano instead of a vocal melody.",
    responses={
        413: {"description": "File exceeds maximum size (25 MB)."},
        415: {"description": "Not a supported audio file."},
        422: {"description": "No playable melody was found in the recording."},
        503: {"description": "Transcription dependencies are not installed."},
    },
)
async def import_audio(
    piano: bool = False,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.api.audio import _detect_format_from_bytes

    content = await _read_upload_file(file, MAX_AUDIO_BYTES)
    audio_format = _detect_format_from_bytes(content[:16])
    if audio_format not in {"mp3", "wav", "flac", "ogg", "m4a"}:
        raise HTTPException(status_code=415, detail="Upload an MP3, WAV, FLAC, OGG or M4A recording.")

    file_hash = hashlib.sha256(content).hexdigest()
    existing = db.query(AudioAsset).filter(AudioAsset.file_hash_sha256 == file_hash).first()
    if existing:
        if existing.user_id != current_user.id:
            raise HTTPException(status_code=409, detail="This recording was already uploaded.")
        job = db.query(ProcessingJob).filter_by(
            audio_asset_id=existing.id, user_id=current_user.id,
            pipeline_version="piano-1.0" if piano else LEAD_VERSION,
        ).first()
        if job and job.song_id:
            return ImportCommitResponse(success=True, song_id=str(job.song_id),
                                        message="This recording was already transcribed.")

    filename = file.filename or "recording"
    title = os.path.splitext(os.path.basename(filename))[0][:255] or "My recording"
    work_dir = tempfile.mkdtemp(prefix="melodix-audio-")
    try:
        audio_path = os.path.join(work_dir, f"original.{audio_format}")
        with open(audio_path, "wb") as handle:
            handle.write(content)
        if audio_format == "m4a":
            # libsndfile cannot decode AAC; ffmpeg converts it when installed.
            if not shutil.which("ffmpeg"):
                raise HTTPException(status_code=415, detail="M4A needs ffmpeg installed. Upload an MP3 or WAV instead.")
            wav_path = os.path.join(work_dir, "original.wav")
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", audio_path, wav_path],
                           check=True, timeout=300)
            audio_path = wav_path
        melody, bpm = await run_in_threadpool(_transcribe_melody, audio_path, filename, piano)
    except ImportError as exc:
        logger.error("Audio transcription dependencies missing", exc_info=exc)
        raise HTTPException(status_code=503, detail="Transcription is not installed. Run: pip install basic-pitch librosa")
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Audio transcription failed", exc_info=exc)
        raise HTTPException(status_code=422, detail="Could not read notes from this recording.")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

    if not melody:
        raise HTTPException(status_code=422, detail="No playable melody was found in this recording.")

    song = Song(
        title=title, composer="Unknown", difficulty="Level 1", bpm=bpm,
        source_type="AUDIO", educational_category="Transcribed", learning_objectives=[], skills_required=[],
        skills_reinforced=[], prerequisite_lesson_slugs=[], missions=[], sections=[], steps=[],
        is_public=False, created_by=current_user.id,
    )
    db.add(song)
    db.flush()
    save_transcribed_melody(
        db, song, current_user.id, melody, original_filename=filename, file_hash=file_hash,
        audio_format=audio_format, file_size_bytes=len(content), source_type="USER_UPLOAD", piano=piano, lead_only=not piano,
    )

    return ImportCommitResponse(success=True, song_id=str(song.id),
                                message=f"Transcribed {len(melody)} notes from {title}.")
