from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.course import (complete_course_lesson, get_course, get_course_lesson, get_gamification, log_lesson_attempt,
                            recommended_review, select_course_path, start_placement, submit_course_attempt,
                            CourseAttemptIn, LessonAttemptIn, LessonCompleteIn)
from app.api.teacher import _next_course_lesson
from app.core.database import Base
from app.db.seed_section_one import seed_section_one
from app.models.curriculum import CurriculumExercise, CurriculumLesson, CurriculumModule, CurriculumUnit, LearningPath
from app.models.course_lesson import CourseLessonRun, CourseLessonAttempt, CourseLessonProgress
from app.models.user_gamification import UserGamification
from app.models.user_exercise_attempt import UserExerciseAttempt
from app.models.user import User


def setup_course():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(email="student@example.com", full_name="Student", role="STUDENT")
    path = LearningPath(title="Ear course", slug="ear-first-piano-foundations")
    module = CurriculumModule(title="Unit", slug="unit", path=path)
    unit = CurriculumUnit(title="Middle C", slug="middle-c", module=module)
    first = CurriculumLesson(title="Hear C", slug="hear-c", unit=unit, display_order=1)
    second = CurriculumLesson(title="Hear D", slug="hear-d", unit=unit, display_order=2)
    CurriculumExercise(title="C practice", lesson=first, content={"concept": {"note": "C4", "pitch_class": "C"}})
    CurriculumExercise(title="D practice", lesson=second, content={"concept": {"note": "D4", "pitch_class": "D"}})
    db.add_all([user, path, module, unit, first, second])
    db.commit()
    return db, user


def test_path_selection_keeps_section_one_priority_and_published_ear_fallback():
    db, user = setup_course()
    seed_section_one(db)
    for version, first in [("legacy", "s1-u1-drills"), ("ear-first", "hear-c")]:
        selected = select_course_path(db, user.id)
        assert selected.version == version
        assert selected.student_id == user.id
        course = get_course(db, user)
        assert course["continue_target"]["href"] == f"/course/lessons/{first}"
        assert _next_course_lesson(db, user.id)["slug"] == first
        assert get_course_lesson(first, db, user)["id"] == str(selected.lessons[0].id)
        assert course["placement_available"] == (version == "legacy")
        if version == "ear-first":
            with pytest.raises(HTTPException) as closed:
                start_placement(db, user)
            assert closed.value.status_code == 409
        selected.path.is_published = False
        db.commit()

    with pytest.raises(HTTPException) as missing:
        get_course(db, user)
    assert missing.value.status_code == 404
    assert _next_course_lesson(db, user.id) is None
    db.close()


def test_incorrect_answer_does_not_reduce_xp_and_a_run_under_600_keeps_next_locked():
    db, user = setup_course()
    db.add(UserGamification(user_id=user.id, xp=15, streak_days=1))
    db.commit()
    course = get_course(db, user)
    lessons = course["modules"][0]["units"][0]["lessons"]
    assert [lesson["status"] for lesson in lessons] == ["available", "locked"]

    with pytest.raises(HTTPException) as locked:
        get_course_lesson("hear-d", db, user)
    assert locked.value.status_code == 403

    result = log_lesson_attempt("hear-c", LessonAttemptIn(step="find", played_note="D4"), db, user)
    assert result == {"correct": False, "target_note": "C4"}
    attempt = db.query(CourseLessonAttempt).one()
    assert attempt.step == "find" and attempt.played_note == "D4" and not attempt.correct
    assert db.query(UserGamification).one().xp == 15

    failed = complete_course_lesson("hear-c", LessonCompleteIn(), db, user)
    assert failed["passed"] is False and failed["score"] == 0 and failed["xp_awarded"] == 0
    assert db.query(UserGamification).one().xp == 15
    assert db.query(CourseLessonRun).count() == 1
    assert [lesson["status"] for lesson in get_course(db, user)["modules"][0]["units"][0]["lessons"]] == ["available", "locked"]

    for _ in range(2):
        log_lesson_attempt("hear-c", LessonAttemptIn(step="find", played_note="C4"), db, user)
    completion = complete_course_lesson("hear-c", LessonCompleteIn(), db, user)
    assert completion["passed"] is True and completion["xp_awarded"] > 0
    assert db.query(UserGamification).one().xp == 15 + completion["xp_awarded"]
    lessons = get_course(db, user)["modules"][0]["units"][0]["lessons"]
    assert [lesson["status"] for lesson in lessons] == ["completed", "available"]
    assert get_course_lesson("hear-d", db, user)["target_note"] == "D4"
    db.close()


def test_ear_identify_wrong_answer_is_recorded_and_recommended_as_advisory_review():
    db, user = setup_course()
    exercise = db.query(CurriculumExercise).filter_by(title="C practice").one()
    exercise.exercise_type = "ear_identify"
    exercise.content = {"concept": {"correct_note": "C4", "options": ["C4", "D4"]}}
    db.commit()
    result = submit_course_attempt(CourseAttemptIn(exercise_id=exercise.id, answer_given="D4",
                                                   input_source="on_screen"), db, user)
    assert result["is_correct"] is False
    row = db.query(UserExerciseAttempt).one()
    assert row.skill_key == "ear_identify:C4_vs_D4" and row.correct is False
    assert recommended_review(db, user) == []
    for _ in range(4):
        submit_course_attempt(CourseAttemptIn(exercise_id=exercise.id, answer_given="D4",
                                              input_source="on_screen"), db, user)
    review = recommended_review(db, user)
    assert review[0]["skill_key"] == "C4"
    assert len(review) == 1 and review[0]["unit_slug"] == "middle-c"
    assert review[0]["accuracy"] == 0
    db.close()


@pytest.mark.parametrize(("lesson_type", "score", "expected_xp", "passed"), [
    ("drill", None, 0, False),
    ("song", 950, 35, True),
])
def test_wrong_answers_never_cost_xp_and_only_a_pass_completes(lesson_type, score, expected_xp, passed):
    db, user = setup_course()
    lesson = db.query(CurriculumLesson).filter_by(slug="hear-c").one()
    lesson.lesson_type = lesson_type
    second_exercise = CurriculumExercise(
        title="Second drill", lesson=lesson, exercise_type="note_match",
        content={"concept": {"target_note": "D4", "target_midi": 62}}, display_order=2,
    )
    db.add(second_exercise)
    db.flush()
    wrong_exercises = [lesson.exercises[0], second_exercise]
    wrong_exercises[0].exercise_type = "locate_note"
    wrong_exercises[0].content = {"concept": {"target_note": "C4", "target_midi": 60}}
    today = datetime.now(timezone.utc).date()
    starting_xp, starting_streak = 40, 6
    db.add(UserGamification(user_id=user.id, xp=starting_xp, streak_days=starting_streak,
                            last_practice_date=today))
    db.commit()

    for exercise, wrong_answer in zip(wrong_exercises, ("D4", "C4")):
        attempt = submit_course_attempt(CourseAttemptIn(
            exercise_id=exercise.id, answer_given=wrong_answer, input_source="on_screen",
        ), db, user)
        assert attempt["is_correct"] is False
        assert "blocked_by_hearts" not in attempt
        assert db.query(UserGamification).one().xp == starting_xp
        assert db.query(UserGamification).one().streak_days == starting_streak

    assert db.query(UserExerciseAttempt).filter_by(user_id=user.id, correct=False).count() == len(wrong_exercises)
    progress_result = complete_course_lesson("hear-c", LessonCompleteIn(score=score), db, user)
    assert "blocked_by_hearts" not in progress_result and "limited" not in progress_result
    progress = db.query(CourseLessonProgress).filter_by(user_id=user.id, lesson_id=lesson.id).one()
    state = db.query(UserGamification).one()
    assert (progress.status == "completed") is passed and (progress.completed_at is not None) is passed
    assert progress_result["xp_awarded"] == expected_xp
    assert state.xp == starting_xp + expected_xp
    assert state.streak_days == starting_streak
    response = get_gamification(db, user)
    assert not {"hearts", "blocked_by_hearts", "limited"} & response.keys()
    db.close()
