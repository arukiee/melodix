import os
import sys

from sqlalchemy import text
from sqlalchemy.orm import Session

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from app.core.database import SessionLocal
from app.models.song import Song


SEED_SONGS = [
    {
        "title": "Twinkle Twinkle Little Star",
        "composer": "Traditional",
        "artist": "Traditional",
        "genre": "Traditional",
        "difficulty": "Beginner",
        "bpm": 80,
        "key_signature": "C Major",
        "time_signature": "4/4",
        "duration": 7,
        "source_type": "MIDI",
        "file_url": "https://cdn.melodix.ai/songs/twinkle_twinkle.mid",
    },
    {
        "title": "Happy Birthday",
        "composer": "Traditional",
        "artist": "Traditional",
        "genre": "Traditional",
        "difficulty": "Beginner",
        "bpm": 100,
        "key_signature": "C Major",
        "time_signature": "3/4",
        "duration": 13,
        "source_type": "MIDI",
        "file_url": "https://cdn.melodix.ai/songs/happy_birthday.mid",
    },
    {
        "title": "Mary Had a Little Lamb",
        "composer": "Traditional",
        "artist": "Traditional",
        "genre": "Traditional",
        "difficulty": "Beginner",
        "bpm": 90,
        "key_signature": "C Major",
        "time_signature": "4/4",
        "duration": 7,
        "source_type": "MIDI",
        "file_url": "https://cdn.melodix.ai/songs/mary_had_a_little_lamb.mid",
    },
    {
        "title": "Ode to Joy",
        "composer": "Ludwig van Beethoven",
        "artist": "Ludwig van Beethoven",
        "genre": "Classical",
        "difficulty": "Beginner",
        "bpm": 120,
        "key_signature": "C Major",
        "time_signature": "4/4",
        "duration": 8,
        "source_type": "MIDI",
        "file_url": "https://cdn.melodix.ai/songs/ode_to_joy.mid",
    },
    {
        "title": "Frère Jacques",
        "composer": "Traditional",
        "artist": "Traditional",
        "genre": "Traditional",
        "difficulty": "Beginner",
        "bpm": 100,
        "key_signature": "C Major",
        "time_signature": "4/4",
        "duration": 7,
        "source_type": "MIDI",
        "file_url": "https://cdn.melodix.ai/songs/frere_jacques.mid",
    },
    {
        "title": "Jingle Bells",
        "composer": "Traditional",
        "artist": "Traditional",
        "genre": "Holiday",
        "difficulty": "Beginner",
        "bpm": 110,
        "key_signature": "C Major",
        "time_signature": "4/4",
        "duration": 6,
        "source_type": "MIDI",
        "file_url": "https://cdn.melodix.ai/songs/jingle_bells.mid",
    },
    {
        "title": "Canon in D — Melody Excerpt",
        "composer": "Johann Pachelbel",
        "artist": "Johann Pachelbel",
        "genre": "Classical",
        "difficulty": "Intermediate",
        "bpm": 80,
        "key_signature": "D Major",
        "time_signature": "4/4",
        "duration": 6,
        "source_type": "MIDI",
        "file_url": "https://cdn.melodix.ai/songs/canon_in_d_excerpt.mid",
    },
    {
        "title": "River Flows in You — Melody Excerpt",
        "composer": "Yiruma",
        "artist": "Yiruma",
        "genre": "Contemporary",
        "difficulty": "Intermediate",
        "bpm": 72,
        "key_signature": "A Major",
        "time_signature": "4/4",
        "duration": 6,
        "source_type": "MIDI",
        "file_url": "https://cdn.melodix.ai/songs/river_flows_in_you_excerpt.mid",
    },
    {
        "title": "Comptine d’un autre été — Melody Excerpt",
        "composer": "Yann Tiersen",
        "artist": "Yann Tiersen",
        "genre": "Contemporary",
        "difficulty": "Intermediate",
        "bpm": 80,
        "key_signature": "A Minor",
        "time_signature": "4/4",
        "duration": 6,
        "source_type": "MIDI",
        "file_url": "https://cdn.melodix.ai/songs/comptine_d_un_autre_ete_excerpt.mid",
    },
]
LEGACY_NOTE_ONLY_TITLES = {
    "Ode to Joy",
    "Ode to Joy (Symphony No. 9)",
    "Moonlight Sonata",
    "Moonlight Sonata (1st Movement - Adagio Sostenuto)",
    "Fur Elise",
    "Prelude in C Major",
    "Prelude in C Major (Well-Tempered Clavier BWV 846)",
}


def _remove_old_seeded_songs(db: Session) -> None:
    allowed_titles = [song["title"] for song in SEED_SONGS]
    songs = (
        db.query(Song)
        .filter(
            Song.title.notin_(allowed_titles),
            (
                Song.file_url.like("https://cdn.melodix.ai/songs/%")
                | Song.title.ilike("%Happy Birthday song%")
                | Song.title.in_(LEGACY_NOTE_ONLY_TITLES)
            ),
        )
        .all()
    )
    if not songs:
        return

    song_ids = [str(song.id) for song in songs]
    placeholders = ", ".join(f":song_{index}" for index in range(len(song_ids)))
    params = {f"song_{index}": song_id for index, song_id in enumerate(song_ids)}

    song_filter = f"SELECT id FROM songs WHERE id IN ({placeholders})"
    job_filter = f"SELECT id FROM processing_jobs WHERE song_id IN ({placeholders})"
    transcription_filter = f"SELECT id FROM transcriptions WHERE song_id IN ({placeholders})"
    variant_filter = (
        "SELECT id FROM difficulty_variants WHERE processing_job_id IN "
        f"({job_filter}) OR transcription_id IN ({transcription_filter})"
    )
    db.execute(text(
        "DELETE FROM transcription_notes WHERE transcription_id IN "
        f"({transcription_filter})"
    ), params)
    db.execute(text(
        "DELETE FROM difficulty_notes WHERE difficulty_variant_id IN "
        f"({variant_filter})"
    ), params)
    db.execute(text(f"DELETE FROM difficulty_variants WHERE processing_job_id IN ({job_filter})"), params)
    db.execute(text(
        "DELETE FROM processing_provenances WHERE processing_job_id IN "
        f"({job_filter})"
    ), params)
    db.execute(text(f"DELETE FROM transcriptions WHERE song_id IN ({song_filter})"), params)
    db.execute(text(f"DELETE FROM processing_jobs WHERE song_id IN ({song_filter})"), params)
    db.execute(text(f"DELETE FROM audio_assets WHERE song_id IN ({song_filter})"), params)
    db.execute(text(f"DELETE FROM song_learning_progress WHERE song_id IN ({song_filter})"), params)
    db.execute(text(f"DELETE FROM saved_songs WHERE song_id IN ({song_filter})"), params)
    db.execute(text(f"DELETE FROM lesson_song WHERE song_id IN ({song_filter})"), params)

    db.query(Song).filter(Song.id.in_(song_ids)).delete(synchronize_session=False)
    print(f"Removed {len(songs)} old seeded songs.")


def seed_expanded_catalog() -> None:
    db: Session = SessionLocal()
    try:
        _remove_old_seeded_songs(db)
        for song_data in SEED_SONGS:
            existing = db.query(Song).filter(Song.title == song_data["title"]).first()
            if not existing:
                db.add(Song(**song_data))
            else:
                for key, value in song_data.items():
                    setattr(existing, key, value)
        db.commit()
        print(f"Successfully seeded {len(SEED_SONGS)} practice songs.")
    except Exception as exc:
        db.rollback()
        raise RuntimeError(f"Error seeding catalog: {exc}") from exc
    finally:
        db.close()


if __name__ == "__main__":
    seed_expanded_catalog()
