from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.api.course import CourseAttemptIn
from app.models.course_learning import CourseConfusionPair, CourseLearnerItem
from app.models.curriculum import CurriculumExercise, CurriculumLesson, CurriculumUnit, CurriculumModule, LearningPath
from app.models.user import User
from app.services.course_learning import (
    baseline_ms_for_item,
    classify_attempt,
    evaluate_course_attempt,
    record_attempt,
)


def test_classifies_adjacent_note():
    result = classify_attempt("D4", "E4", 500, 500, 0)
    assert result.is_correct is False
    assert result.error_type == "adjacent_key"


def test_classifies_octave_error():
    result = classify_attempt("D4", "D5", 500, 500, 0)
    assert result.error_type == "octave_error"


def test_classifies_slow_correct_and_hint_dependency():
    assert classify_attempt("D4", "D4", 1001, 500, 0).error_type == "slow_correct"
    assert classify_attempt("D4", "D4", 500, 500, 1).error_type == "hint_dependent"


def test_hearing_and_finding_errors_are_separate():
    heard_wrong = evaluate_course_attempt(
        exercise_type="listen_and_identify",
        expected_identity="D",
        expected_note="D4",
        answer_given="E",
        notes_played=[],
        response_time_ms=500,
        baseline_ms=None,
        hints_used=0,
    )
    assert heard_wrong.error_type == "identified_wrong"

    played_wrong = evaluate_course_attempt(
        exercise_type="find_and_play",
        expected_identity="D",
        expected_note="D4",
        answer_given="D",
        notes_played=[{"note": "E4"}],
        response_time_ms=500,
        baseline_ms=None,
        hints_used=0,
    )
    assert played_wrong.error_type == "played_wrong_key"


def test_tampered_expected_or_correct_values_cannot_change_server_evaluation():
    result = evaluate_course_attempt(
        exercise_type="listen_and_identify",
        expected_identity="D",
        expected_note="D4",
        answer_given="E",
        notes_played=[],
        response_time_ms=500,
        baseline_ms=None,
        hints_used=0,
    )
    assert result.is_correct is False


def test_attempt_payload_rejects_client_evaluation_fields():
    from pydantic import ValidationError

    try:
        CourseAttemptIn(
            exercise_id="00000000-0000-0000-0000-000000000001",
            input_source="on_screen",
            expected_answer="D",
            correct=True,
        )
    except ValidationError:
        pass
    else:
        raise AssertionError("client evaluation fields must be rejected")


def test_simulated_learners_update_confusions_and_mastery():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(email="learner@example.com", full_name="Learner", role="STUDENT")
    path = LearningPath(title="Path", slug="path")
    module = CurriculumModule(title="Module", slug="module", path=path)
    unit = CurriculumUnit(title="Unit", slug="unit", module=module)
    lesson = CurriculumLesson(title="Lesson", slug="lesson", unit=unit)
    exercise = CurriculumExercise(
        title="D", lesson=lesson, content={"concept": {"kind": "note", "note": "D4", "pitch_class": "D"}}
    )
    db.add_all([user, path, module, unit, lesson, exercise])
    db.commit()

    for _ in range(3):
        evaluated = evaluate_course_attempt(
            exercise_type="listen_and_identify",
            expected_identity="D", expected_note="D4", answer_given="E",
            notes_played=[], response_time_ms=500, baseline_ms=None, hints_used=0,
        )
        record_attempt(
            db, user_id=user.id, lesson_id=lesson.id, exercise_id=exercise.id,
            item_key="D", category="note", exercise_type="DRILL", input_source="on_screen",
            expected_answer="D", given_answer="E", actual_notes=[], response_time_ms=500,
            hints_used=0, replays_used=0, evaluated=evaluated,
        )
    pair = db.query(CourseConfusionPair).one()
    learner = db.query(CourseLearnerItem).one()
    assert pair.expected_item == "D" and pair.answered_item == "E" and pair.count == 3
    assert learner.mastery == 0.2 and learner.box == 1

    evaluated = evaluate_course_attempt(
        exercise_type="find_and_play",
        expected_identity="D", expected_note="D4", answer_given="D",
        notes_played=[{"note": "E4"}], response_time_ms=500, baseline_ms=None, hints_used=0,
    )
    attempt = record_attempt(
        db, user_id=user.id, lesson_id=lesson.id, exercise_id=exercise.id,
        item_key="D", category="note", exercise_type="DRILL", input_source="on_screen",
        expected_answer="D", given_answer="D", actual_notes=[{"note": "E4"}],
        response_time_ms=500, hints_used=0, replays_used=0, evaluated=evaluated,
    )
    assert attempt.error_type == "played_wrong_key"
    assert attempt.is_correct is False


def test_evaluator_requires_type_specific_answers_and_rejects_extras():
    for payload in (
        {"exercise_type": "listen_and_identify", "answer_given": None, "notes_played": []},
        {"exercise_type": "listen_and_play", "answer_given": None, "notes_played": []},
        {"exercise_type": "find_and_play", "answer_given": "D", "notes_played": []},
    ):
        result = evaluate_course_attempt(
            **payload,
            expected_identity="D",
            expected_note="D4",
            response_time_ms=500,
            baseline_ms=None,
            hints_used=0,
        )
        assert result.is_correct is False
        assert result.error_type == "invalid"

    all_keys = evaluate_course_attempt(
        exercise_type="find_and_play", expected_identity="D", expected_note="D4",
        answer_given=None, notes_played=[{"note": note} for note in ("C4", "D4", "E4", "F4")],
        response_time_ms=500, baseline_ms=None, hints_used=0,
    )
    assert all_keys.is_correct is False and all_keys.error_type == "played_wrong_key"

    echo = evaluate_course_attempt(
        exercise_type="echo", expected_identity="D", expected_note="D4",
        answer_given=None, notes_played=[{"note": "D4"}, {"note": "E4"}],
        expected_notes=("D4", "D4"), response_time_ms=500, baseline_ms=None, hints_used=0,
    )
    assert echo.error_type == "random_note"


def test_wrong_note_and_chord_classification():
    assert classify_attempt(
        "D4", "E4", 1, None, 0
    ).error_type == "adjacent_key"
    assert classify_attempt(
        "D4", "D5", 1, None, 0
    ).error_type == "octave_error"
    assert classify_attempt(
        "D4", "A4", 1, None, 0
    ).error_type == "random_note"
    assert evaluate_course_attempt(
        exercise_type="find_and_play", expected_identity="D", expected_note="D4",
        answer_given=None, notes_played=[{"note": "E4"}], response_time_ms=1,
        baseline_ms=None, hints_used=0,
    ).error_type == "played_wrong_key"
    for notes, expected in (
        ([{"note": "C4", "quality": "minor"}], "wrong_quality"),
        ([{"note": "C4", "quality": "major"}], "missing_note"),
        ([{"note": "C4"}, {"note": "E4"}, {"note": "G4"}, {"note": "B4"}], "extra_note"),
        ([{"note": "C4", "quality": "major", "inversion": "first"},
          {"note": "E4"}, {"note": "G4"}], "wrong_inversion"),
    ):
        assert evaluate_course_attempt(
            exercise_type="chord", expected_identity="C", expected_note="C4",
            answer_given=None, notes_played=notes, expected_notes=("C4", "E4", "G4"),
            expected_quality="major", expected_inversion="root",
            response_time_ms=1, baseline_ms=None, hints_used=0,
        ).error_type == expected


def test_baseline_is_median_per_item_and_exercise_type():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(email="baseline@example.com", full_name="Baseline", role="STUDENT")
    path = LearningPath(title="Path", slug="baseline-path")
    module = CurriculumModule(title="Module", slug="baseline-module", path=path)
    unit = CurriculumUnit(title="Unit", slug="baseline-unit", module=module)
    lesson = CurriculumLesson(title="Lesson", slug="baseline-lesson", unit=unit)
    exercise = CurriculumExercise(title="D", lesson=lesson, exercise_type="EAR_FIRST")
    db.add_all([user, path, module, unit, lesson, exercise])
    db.commit()
    for duration in (400, 600, 500):
        record_attempt(
            db, user_id=user.id, lesson_id=lesson.id, exercise_id=exercise.id,
            item_key="D", category="note", exercise_type="EAR_FIRST",
            input_source="on_screen", expected_answer="D", given_answer="D",
            actual_notes=[{"note": "D4"}], response_time_ms=duration,
            hints_used=0, replays_used=0,
        )
    assert baseline_ms_for_item(
        db, user_id=user.id, item_key="D", exercise_type="EAR_FIRST"
    ) == 500
    slow = evaluate_course_attempt(
        exercise_type="find_and_play", expected_identity="D", expected_note="D4",
        answer_given=None, notes_played=[{"note": "D4"}], response_time_ms=800,
        baseline_ms=500, hints_used=0,
    )
    assert slow.error_type == "slow_correct"
