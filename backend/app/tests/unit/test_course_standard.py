import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.course import LessonCompleteIn, complete_course_lesson, start_standard
from app.db.seed_section_one import seed_section_one
from app.models.course_lesson import CourseLessonProgress, CourseLessonRun, CourseLessonAttempt
from app.models.curriculum import CurriculumLesson
from app.models.user import User
from app.services.course_song import Performance, Press, StartSong, score_performance
from app.tests.unit.test_course_lesson import setup_course
from app.tests.unit.course_song_fixture import standard_take


@pytest.fixture
def song():
    db, user = setup_course()
    seed_section_one(db)
    drills = db.query(CurriculumLesson).filter_by(slug="s1-u1-drills").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=drills.id, status="completed", best_score=400))
    db.commit()
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u1-song").one()
    yield db, user, lesson, standard_take(db, user, lesson)
    db.close()


def test_standard_repeat_and_extra_alignment(song):
    _, _, lesson, performance = song
    notes = lesson.song.golden_midi
    assert score_performance(notes, performance, 150)["score"] == 1000
    keys = performance.presses
    keys.pop(7)
    keys.insert(1, Press(id=1, pitch=71, down_ms=300, up_ms=400))
    for i, key in enumerate(keys):
        key.id = i
    result = score_performance(notes, performance, 150)
    assert result["extra_press_ids"] == [1]
    assert [i for i, n in enumerate(result["note_results"]) if n["outcome"] != "correct"] == [7]
    assert result["misses"] == 1 and result["score"] == 941


def test_independent_pitch_timing_and_hold_results(song):
    _, _, lesson, perf = song
    keys = perf.presses
    keys[0].pitch += 12
    keys[1].down_ms -= 151
    keys[2].down_ms += 151
    keys[3].up_ms = keys[3].down_ms + 100
    keys[4].up_ms = keys[4].down_ms + 1400
    keys[-1].up_ms = None
    result = score_performance(lesson.song.golden_midi, perf, 150)
    notes = result["note_results"]
    assert [r["outcome"] for r in notes[:3]] == ["wrong", "early", "late"]
    assert notes[0]["played"] == "E5" and result["score"] == 924
    assert [notes[i]["hold"] for i in (3, 4, -1)] == ["short", "long", None]


def test_take_identity_lock_replay_and_history(song):
    db, user, lesson, perf = song
    other = User(email="other@example.com", full_name="Other", role="STUDENT")
    db.add(other)
    db.commit()
    payload = LessonCompleteIn(performance=perf)
    for slug, student in [(lesson.slug, other), ("s1-u2-song", user)]:
        with pytest.raises(HTTPException) as rejection:
            complete_course_lesson(slug, payload, db, student)
        assert rejection.value.status_code == 404
        db.rollback()
    with pytest.raises(HTTPException) as locked:
        start_standard("s1-u2-song", StartSong(version="0" * 64, tolerance_ms=100), db, user)
    assert locked.value.status_code == 403
    with pytest.raises(HTTPException):
        complete_course_lesson(lesson.slug, LessonCompleteIn(score=1000), db, user)
    assert not db.query(CourseLessonRun).count()
    result = complete_course_lesson(lesson.slug, payload, db, user)
    assert result["score"] == 1000 and result["xp_awarded"] == 35
    assert complete_course_lesson(lesson.slug, payload, db, user) == result
    perf.presses[0].pitch += 1
    with pytest.raises(HTTPException) as conflict:
        complete_course_lesson(lesson.slug, payload, db, user)
    assert conflict.value.status_code == 409
    assert db.query(CourseLessonRun).count() == 1
    assert db.query(CourseLessonAttempt).count() == len(perf.presses)
    assert db.query(CourseLessonProgress).filter_by(best_score=400).one().status == "completed"


def test_invalid_takes_do_not_unlock(song):
    db, user, lesson, perf = song
    with pytest.raises(ValidationError):
        LessonCompleteIn(note_results=[{"outcome": "correct"}])
    with pytest.raises(ValidationError):
        Press(id=0, pitch=60, down_ms=float("nan"), up_ms=None)
    with pytest.raises(ValidationError):
        Performance(take_id=perf.take_id, presses=[], elapsed_ms=1000)
    for change in ({"id": 0}, {"down_ms": -1}, {"up_ms": 10}, {"up_ms": 99999}, {"pitch": 64, "down_ms": 400}):
        bad = perf.model_copy(deep=True)
        bad.presses[1] = bad.presses[1].model_copy(update=change)
        with pytest.raises(HTTPException):
            complete_course_lesson(lesson.slug, LessonCompleteIn(performance=bad), db, user)
        db.rollback()
    with pytest.raises(HTTPException):
        complete_course_lesson(lesson.slug, LessonCompleteIn(performance=perf.model_copy(update={"elapsed_ms": 1})), db, user)
    lesson.song.bpm += 1
    with pytest.raises(HTTPException) as stale:
        complete_course_lesson(lesson.slug, LessonCompleteIn(performance=perf), db, user)
    assert stale.value.status_code == 409
    assert not db.query(CourseLessonRun).count()


def test_clock_expiry_and_locked_completion(song):
    from datetime import datetime, timedelta, timezone
    from app.models.course_lesson import CourseSongTake

    db, user, lesson, perf = song
    payload = LessonCompleteIn(performance=perf)
    take = db.get(CourseSongTake, perf.take_id)
    for seconds, status in [(0, 422), (24 * 3600, 409)]:
        take.started_at = datetime.now(timezone.utc) - timedelta(seconds=seconds)
        with pytest.raises(HTTPException) as refusal:
            complete_course_lesson(lesson.slug, payload, db, user)
        assert refusal.value.status_code == status
        db.rollback()
    db.query(CourseLessonProgress).delete()
    db.commit()
    with pytest.raises(HTTPException) as locked:
        complete_course_lesson(lesson.slug, payload, db, user)
    assert locked.value.status_code == 403
    db.rollback()
    assert not db.query(CourseLessonRun).count()
    assert not db.get(CourseSongTake, perf.take_id).result


def test_unit_25_localized_wrong_note_and_clean_retry():
    db, user = setup_course()
    seed_section_one(db)
    drills = db.query(CurriculumLesson).filter_by(slug="s1-u25-drills").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=drills.id, status="completed", best_score=950))
    db.commit()
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u25-song").one()
    for wrong, score, xp in [(True, 978, 35), (False, 1000, 0)]:
        perf = standard_take(db, user, lesson)
        if wrong:
            perf.presses[8].pitch = 64
        result = complete_course_lesson(lesson.slug, LessonCompleteIn(performance=perf), db, user)
        assert (result["score"], result["xp_awarded"]) == (score, xp)
        assert [i for i, n in enumerate(result["note_results"]) if n["outcome"] != "correct"] == ([8] if wrong else [])
    db.close()
