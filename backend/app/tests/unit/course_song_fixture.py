from datetime import timedelta
from uuid import UUID

from app.api.course import start_standard
from app.models.course_lesson import CourseSongTake
from app.models.curriculum import CurriculumSong
from app.services.course_song import Performance, Press, StartSong, song_version


def add_test_song(lesson):
    lesson.song = CurriculumSong(title="Steps", bpm=60, time_signature={"numerator": 4, "denominator": 4},
                                 golden_midi=[{"midi": 60 + i % 2 * 2, "start_ms": 1000 * i, "duration_ms": 1000}
                                              for i in range(20)])


def standard_take(db, user, lesson):
    start = StartSong(version=song_version(lesson.song), tolerance_ms=150)
    token = start_standard(lesson.slug, start, db, user)
    take = db.get(CourseSongTake, UUID(token["take_id"]))
    take.started_at -= timedelta(minutes=2)
    db.commit()
    notes = lesson.song.golden_midi
    presses = [Press(id=i, pitch=n["midi"], down_ms=n["start_ms"], up_ms=n["start_ms"] + n["duration_ms"])
               for i, n in enumerate(notes)]
    return Performance(**token, elapsed_ms=presses[-1].up_ms, presses=presses)
