from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.course import (CourseAttemptIn, LessonAttemptIn, LessonCompleteIn, complete_course_lesson, get_course,
                            log_lesson_attempt, submit_course_attempt)
from app.core.database import Base
from app.models.course_lesson import CourseLessonProgress, CourseLessonRun
from app.models.curriculum import CurriculumExercise, CurriculumLesson, CurriculumModule, CurriculumUnit, LearningPath
from app.models.user import User
from app.models.user_exercise_attempt import UserExerciseAttempt


def setup_path():
    db = sessionmaker(bind=create_engine("sqlite://"))()
    Base.metadata.create_all(db.get_bind())
    user = User(email="runner@example.com", full_name="Runner", role="STUDENT")
    path = LearningPath(title="Section 1", slug="section-one-foundations", is_published=True)
    module = CurriculumModule(title="Section", slug="section-one", path=path)
    unit = CurriculumUnit(title="Unit 1", slug="u1", module=module)
    drills = CurriculumLesson(title="Drills", slug="s1-u1-drills", unit=unit, display_order=1, lesson_type="drill")
    song = CurriculumLesson(title="Song", slug="s1-u1-song", unit=unit, display_order=2, lesson_type="song")
    for order, kind in enumerate(["locate_note", "note_match", "create_note"], 1):
        CurriculumExercise(title=kind, lesson=drills, exercise_type=kind, display_order=order,
                           content={"concept": {"kind": kind, "target_note": "C4", "target_midi": 60}})
    db.add_all([user, path, module, unit, drills, song])
    db.commit()
    return db, user, drills


def answer(db, user, exercise, given):
    return submit_course_attempt(CourseAttemptIn(exercise_id=exercise.id, answer_given=given, input_source="on_screen"), db, user)


def run(db, user, drills, answers, browser_score=None):
    for exercise, given in zip(drills.exercises, answers):
        answer(db, user, exercise, given)
    return complete_course_lesson("s1-u1-drills", LessonCompleteIn(score=browser_score), db, user)


def statuses(db, user):
    return [lesson["status"] for lesson in get_course(db, user)["modules"][0]["units"][0]["lessons"]]


def refused(db, user):
    with pytest.raises(HTTPException) as error:
        complete_course_lesson("s1-u1-drills", LessonCompleteIn(score=1000), db, user)
    assert error.value.status_code == 409
    return error.value.detail["code"]


def test_partial_run_is_refused_not_scored():
    db, user, drills = setup_path()
    answer(db, user, drills.exercises[0], "C4")
    assert refused(db, user) == "run_incomplete"
    assert db.query(CourseLessonRun).count() == 0


def test_run_under_600_keeps_next_locked_and_ignores_browser_score():
    db, user, drills = setup_path()
    result = run(db, user, drills, ["C4", "D4", "D4"], browser_score=1000)
    assert result["score"] == 333 and result["passed"] is False and result["xp_awarded"] == 0
    assert result["next_unlocked"] is False
    assert statuses(db, user) == ["available", "locked"]
    assert db.query(CourseLessonRun).count() == 1


def test_run_at_600_or_more_unlocks_next():
    db, user, drills = setup_path()
    result = run(db, user, drills, ["C4", "C4", "D4"])
    assert result["score"] == 667 and result["passed"] is True and result["stars"] == 1 and result["next_unlocked"]
    assert statuses(db, user) == ["completed", "available"]


def test_first_try_counts_and_a_finished_run_starts_the_next_one_empty():
    db, user, drills = setup_path()
    answer(db, user, drills.exercises[0], "D4")  # wrong first try, then a retry
    result = run(db, user, drills, ["C4", "C4", "C4"])
    assert result["score"] == 667
    assert refused(db, user) == "run_incomplete"


def test_expired_run_is_refused_then_a_fresh_run_scores():
    db, user, drills = setup_path()
    for exercise in drills.exercises:
        answer(db, user, exercise, "C4")
    for row in db.query(UserExerciseAttempt).all():
        row.attempted_at = datetime.now(timezone.utc) - timedelta(hours=3)
    db.commit()
    assert refused(db, user) == "run_expired"
    assert run(db, user, drills, ["C4", "D4", "D4"])["score"] == 333


def test_review_answers_never_write_run_rows_or_enter_the_run_score():
    db, user, drills = setup_path()
    for _ in range(3):
        log_lesson_attempt("s1-u1-drills", LessonAttemptIn(step="find", played_note="D4"), db, user)
    # Only lesson-run answers may write user_exercise_attempts.
    assert db.query(UserExerciseAttempt).count() == 0
    assert refused(db, user) == "run_incomplete"
    assert run(db, user, drills, ["C4", "C4", "C4"])["score"] == 1000


def test_lesson_completed_before_the_pass_rule_stays_open_and_never_relocks():
    db, user, drills = setup_path()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=drills.id, status="completed", best_score=300, attempts=1))
    db.commit()
    assert statuses(db, user) == ["completed", "available"]
    result = run(db, user, drills, ["D4", "D4", "D4"])
    assert result["passed"] is False and result["status"] == "completed"
    assert statuses(db, user) == ["completed", "available"]


def test_song_score_without_evidence_is_refused():
    db, user, drills = setup_path()
    run(db, user, drills, ["C4", "C4", "C4"])
    with pytest.raises(HTTPException) as fake:
        complete_course_lesson("s1-u1-song", LessonCompleteIn(score=640), db, user)
    assert fake.value.status_code == 422
