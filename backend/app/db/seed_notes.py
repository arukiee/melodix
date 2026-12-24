"""
Seeding script for Melodix canonical melody transcriptions and notes.
Seeds real, playable note sequences for core piano pieces so practice mode works end-to-end.
"""

import uuid
import hashlib
from typing import List, Dict, Any
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, engine, Base
from app.models.user import User
from app.models.song import Song
from app.models.audio_asset import AudioAsset
from app.models.processing_job import ProcessingJob, ProcessingJobStage
from app.models.transcription import Transcription
from app.models.transcription_note import TranscriptionNote
from app.models.provenance import ProcessingProvenance

NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']

def midi_to_name(midi: int) -> str:
    """Convert MIDI number (e.g. 60) to pitch name with octave (e.g. 'C4')."""
    octave = (midi // 12) - 1
    return f"{NOTE_NAMES[midi % 12]}{octave}"

# Every song is written in beats (quarter note = 1) so onsets follow the song's own BPM
# and each note ends when the score says it does.
_TWINKLE_A1 = [60, 60, 67, 67, 69, 69, 67]
_TWINKLE_A2 = [65, 65, 64, 64, 62, 62, 60]
_TWINKLE_B = [67, 67, 65, 65, 64, 64, 62]
_TWINKLE_BEATS = [1, 1, 1, 1, 1, 1, 2]
_ODE_A = [64, 64, 65, 67, 67, 65, 64, 62, 60, 60, 62, 64, 64, 62, 62]
_ODE_A2 = [64, 64, 65, 67, 67, 65, 64, 62, 60, 60, 62, 64, 62, 60, 60]
_ODE_A_BEATS = [1] * 12 + [1.5, 0.5, 2]
_JINGLE_A = [64, 64, 64, 64, 64, 64, 64, 67, 60, 62, 64]
_JINGLE_A_BEATS = [1, 1, 2, 1, 1, 2, 1, 1, 1.5, 0.5, 4]

SONG_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "title": "Twinkle Twinkle Little Star",
        "artist": "Traditional",
        "composer": "Traditional",
        "genre": "Traditional",
        "difficulty": "Beginner",
        "bpm": 80,
        # Whole song: A A' B B A A'.
        "notes": _TWINKLE_A1 + _TWINKLE_A2 + _TWINKLE_B * 2 + _TWINKLE_A1 + _TWINKLE_A2,
        "beats": _TWINKLE_BEATS * 6,
    },
    {
        "title": "Happy Birthday",
        "artist": "Traditional",
        "composer": "Traditional",
        "genre": "Traditional",
        "difficulty": "Beginner",
        "bpm": 100,
        "beats_per_bar": 3,
        "pickup_beats": 1,
        # Four lines, each opening on the dotted "Hap-py" pickup.
        "notes": [
            60, 60, 62, 60, 65, 64,
            60, 60, 62, 60, 67, 65,
            60, 60, 72, 69, 65, 64, 62,
            70, 70, 69, 65, 67, 65,
        ],
        "beats": [
            0.75, 0.25, 1, 1, 1, 2,
            0.75, 0.25, 1, 1, 1, 2,
            0.75, 0.25, 1, 1, 1, 1, 1,
            0.75, 0.25, 1, 1, 1, 3,
        ],
    },
    {
        "title": "Mary Had a Little Lamb",
        "artist": "Traditional",
        "composer": "Traditional",
        "genre": "Traditional",
        "difficulty": "Beginner",
        "bpm": 90,
        "notes": [64, 62, 60, 62, 64, 64, 64, 62, 62, 62, 64, 67, 67,
                  64, 62, 60, 62, 64, 64, 64, 64, 62, 62, 64, 62, 60],
        "beats": [1, 1, 1, 1, 1, 1, 2, 1, 1, 2, 1, 1, 2,
                  1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 4],
    },
    {
        "title": "Ode to Joy",
        "artist": "Ludwig van Beethoven",
        "composer": "Ludwig van Beethoven",
        "genre": "Classical",
        "difficulty": "Beginner",
        "bpm": 120,
        # The theme's two phrases (the middle section dips to G3, below the five-finger C position).
        "notes": _ODE_A + _ODE_A2,
        "beats": _ODE_A_BEATS * 2,
    },
    {
        "title": "Frère Jacques",
        "artist": "Traditional",
        "composer": "Traditional",
        "genre": "Traditional",
        "difficulty": "Beginner",
        "bpm": 100,
        "notes": [60, 62, 64, 60] * 2 + [64, 65, 67] * 2 + [67, 69, 67, 65, 64, 60] * 2 + [60, 55, 60] * 2,
        "beats": [1, 1, 1, 1] * 2 + [1, 1, 2] * 2 + [0.5, 0.5, 0.5, 0.5, 1, 1] * 2 + [1, 1, 2] * 2,
    },
    {
        "title": "Jingle Bells",
        "artist": "Traditional",
        "composer": "Traditional",
        "genre": "Holiday",
        "difficulty": "Beginner",
        "bpm": 110,
        # The chorus.
        "notes": _JINGLE_A + [65, 65, 65, 65, 65, 64, 64, 64, 64, 64, 62, 62, 64, 62, 67]
                 + _JINGLE_A + [65, 65, 65, 65, 65, 64, 64, 64, 64, 67, 67, 65, 62, 60],
        "beats": _JINGLE_A_BEATS + [1, 1, 1.5, 0.5, 1, 1, 1, 0.5, 0.5, 1, 1, 1, 1, 2, 2]
                 + _JINGLE_A_BEATS + [1, 1, 1, 1, 1, 1, 1, 0.5, 0.5, 1, 1, 1, 1, 4],
    },
    {
        "title": "Canon in D — Melody Excerpt",
        "artist": "Johann Pachelbel",
        "composer": "Johann Pachelbel",
        "genre": "Classical",
        "difficulty": "Intermediate",
        "bpm": 80,
        "notes": [62, 57, 59, 54, 55, 50, 55, 57, 62, 57, 59, 54],
        "beats": [2] * 11 + [4],
    },
    {
        "title": "River Flows in You — Melody Excerpt",
        "artist": "Yiruma",
        "composer": "Yiruma",
        "genre": "Contemporary",
        "difficulty": "Intermediate",
        "bpm": 72,
        "notes": [69, 76, 78, 79, 78, 76, 74, 76, 69, 76, 78, 79],
        "beats": [1] * 11 + [2],
    },
    {
        "title": "Comptine d’un autre été — Melody Excerpt",
        "artist": "Yann Tiersen",
        "composer": "Yann Tiersen",
        "genre": "Contemporary",
        "difficulty": "Intermediate",
        "bpm": 80,
        "notes": [69, 76, 81, 80, 76, 74, 76, 69, 76, 81, 80, 76],
        "beats": [1] * 11 + [2],
    },
]


def bar_position(song_def: Dict[str, Any], beat: float) -> tuple[int, float]:
    """1-based bar number and beat in bar; a pickup sits at the end of bar 0."""
    per_bar = song_def.get("beats_per_bar", 4)
    shifted = beat + (per_bar - song_def["pickup_beats"]) % per_bar if song_def.get("pickup_beats") else beat
    return int(shifted // per_bar) + (0 if song_def.get("pickup_beats") else 1), float(shifted % per_bar + 1)


def seed_timeline(song_def):
    """(start seconds, length seconds, start beat) for each note."""
    beat = 0.0
    for length in song_def["beats"]:
        yield beat * 60 / song_def["bpm"], length * 60 / song_def["bpm"], beat
        beat += length


def seed_transcriptions_and_notes(db: Session):
    # Ensure all tables exist
    Base.metadata.create_all(bind=engine)

    # 1. Get or create a default user for ownership
    user = db.query(User).first()
    if not user:
        user = User(
            id=uuid.uuid4(),
            email="admin@melodix.com",
            full_name="Admin",
            role="ADMIN",
            auth_provider="EMAIL",
            onboarding_completed=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    print(f"Using user {user.email} (ID: {user.id}) for seeding.")

    seeded_summary = []

    for song_def in SONG_DEFINITIONS:
        title = song_def["title"]
        midi_notes = song_def["notes"]
        timeline = list(seed_timeline(song_def))
        total_duration = timeline[-1][0] + timeline[-1][1]

        # 2. Find or create the song
        song = db.query(Song).filter(Song.title == title, Song.artist == song_def["artist"],
                                     Song.is_public.is_(True), Song.deleted_at.is_(None)).first()
        if not song:
            song = Song(
                id=uuid.uuid4(),
                title=title,
                artist=song_def["artist"],
                composer=song_def["composer"],
                genre=song_def["genre"],
                difficulty=song_def["difficulty"],
                bpm=song_def["bpm"],
                duration=int(total_duration),
                source_type="MIDI",
                is_learnable=True,
            )
            db.add(song)
            db.commit()
            db.refresh(song)
            print(f"[+] Created song: {song.title} (ID: {song.id})")
        else:
            print(f"[*] Found existing song: {song.title} (ID: {song.id})")

        # 3. Find or create AudioAsset
        slug = title.lower().replace(" ", "_").replace("'", "")
        file_hash = hashlib.sha256(slug.encode("utf-8")).hexdigest()
        
        audio_asset = db.query(AudioAsset).filter(
            AudioAsset.song_id == song.id,
            AudioAsset.format == 'mid'
        ).first()

        if not audio_asset:
            hash_owner = db.query(AudioAsset).filter(
                AudioAsset.file_hash_sha256 == file_hash
            ).first()
            if hash_owner:
                file_hash = hashlib.sha256(
                    f"{slug}:{song.id}".encode("utf-8")
                ).hexdigest()
            audio_asset = AudioAsset(
                id=uuid.uuid4(),
                user_id=user.id,
                song_id=song.id,
                source_type="USER_MIDI",
                original_filename=f"{slug}.mid",
                file_hash_sha256=file_hash,
                storage_path=f"midi/{slug}.mid",
                format="mid",
                duration_seconds=total_duration,
                file_size_bytes=len(midi_notes) * 32,
                is_valid=True,
            )
            db.add(audio_asset)
            db.commit()
            db.refresh(audio_asset)
            print(f"    -> Created AudioAsset: {audio_asset.id}")
        else:
            audio_asset.is_valid = True
            audio_asset.duration_seconds = total_duration
            db.commit()

        # 4. Find or create completed ProcessingJob
        processing_job = db.query(ProcessingJob).filter(
            ProcessingJob.audio_asset_id == audio_asset.id
        ).first()

        if not processing_job:
            processing_job = ProcessingJob(
                id=uuid.uuid4(),
                audio_asset_id=audio_asset.id,
                song_id=song.id,
                user_id=user.id,
                status=ProcessingJobStage.COMPLETED.value,
                progress_percent=100,
                pipeline_version="1.0.0",
                stage_log=[
                    {"stage": "validating", "result": "valid"},
                    {"stage": "transcribing", "result": "seeded_melody"},
                    {"stage": "completed", "result": "success"}
                ],
            )
            db.add(processing_job)
            db.commit()
            db.refresh(processing_job)
            print(f"    -> Created ProcessingJob: {processing_job.id}")
        else:
            processing_job.status = ProcessingJobStage.COMPLETED.value
            processing_job.progress_percent = 100
            db.commit()

        # 5. Find or create ProcessingProvenance
        provenance = db.query(ProcessingProvenance).filter(
            ProcessingProvenance.processing_job_id == processing_job.id
        ).first()

        if not provenance:
            provenance = ProcessingProvenance(
                id=uuid.uuid4(),
                processing_job_id=processing_job.id,
                song_id=song.id,
                audio_asset_id=audio_asset.id,
                pipeline_version="1.0.0",
                source_type="MIDI",
                file_hash=audio_asset.file_hash_sha256,
                audio_duration=total_duration,
                transcription_model="seeded_melody",
                transcription_model_version="1.0",
                tempo_value=float(song.bpm or 100.0),
                note_count=len(midi_notes),
            )
            db.add(provenance)
            db.commit()
            db.refresh(provenance)
            print(f"    -> Created ProcessingProvenance: {provenance.id}")

        # 6. Find or create Transcription
        transcription = db.query(Transcription).filter(
            Transcription.processing_job_id == processing_job.id
        ).first()

        if not transcription:
            transcription = Transcription(
                id=uuid.uuid4(),
                processing_job_id=processing_job.id,
                audio_asset_id=audio_asset.id,
                song_id=song.id,
                model_name="seeded_melody",
                model_version="1.0",
                note_count=len(midi_notes),
                duration_seconds=total_duration,
                processing_time_ms=50,
            )
            db.add(transcription)
            db.commit()
            db.refresh(transcription)
            print(f"    -> Created Transcription: {transcription.id}")
        else:
            transcription.note_count = len(midi_notes)
            transcription.duration_seconds = total_duration
            db.commit()

        # Link transcription to provenance
        provenance.transcription_id = transcription.id
        db.commit()

        # 7. Update TranscriptionNote rows in place (by sequence) so saved note results keep their links
        existing = {row.sequence_index: row for row in db.query(TranscriptionNote).filter(
            TranscriptionNote.transcription_id == transcription.id)}
        for row in existing.values():
            if row.sequence_index >= len(midi_notes):
                db.delete(row)

        created_notes = []
        for idx, midi in enumerate(midi_notes):
            start_t, note_dur, beat = timeline[idx]
            pitch_name = midi_to_name(midi)
            measure_num, beat_pos = bar_position(song_def, beat)
            note_row = existing.get(idx) or TranscriptionNote(transcription_id=transcription.id, sequence_index=idx)
            note_row.midi_number = midi
            note_row.note_name = pitch_name
            note_row.start_time = start_t
            note_row.end_time = start_t + note_dur
            note_row.duration = note_dur
            note_row.velocity = 80
            note_row.confidence = 1.0
            note_row.is_validated = True
            note_row.validation_action = "KEEP"
            note_row.validation_reason = "Seeded canonical melody note"
            note_row.hand = "RIGHT"
            note_row.measure_number = measure_num
            note_row.beat_position = beat_pos
            db.add(note_row)
            created_notes.append(f"{pitch_name} (MIDI {midi}) @ {start_t:.2f}s")

        db.commit()
        print(f"    -> Seeded {len(created_notes)} TranscriptionNotes: {', '.join(created_notes[:4])}...")
        seeded_summary.append({
            "song": song.title,
            "song_id": str(song.id),
            "job_id": str(processing_job.id),
            "note_count": len(created_notes),
            "notes": [midi_to_name(m) for m in midi_notes]
        })

    print("\n========================================================")
    print("Seeding completed successfully!")
    for s in seeded_summary:
        print(f" • {s['song']} (Job ID: {s['job_id']}) -> {s['note_count']} notes: {' '.join(s['notes'])}")
    print("========================================================\n")


if __name__ == "__main__":
    db = SessionLocal()
    try:
        seed_transcriptions_and_notes(db)
    finally:
        db.close()
