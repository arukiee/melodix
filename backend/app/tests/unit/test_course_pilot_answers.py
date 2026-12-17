from pathlib import Path
from runpy import run_path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from app.api.course import CourseAttemptIn, LessonCompleteIn, complete_course_lesson, get_course, submit_course_attempt
from app.core.config import settings
from app.core.database import Base
from app.db.course_pilot import PILOT_ID, PILOT_SLUG, pilot_path
from app.db.seed_course_pilot import seed_course_pilot
from app.db.seed_section_one import seed_section_one
from app.models.course_lesson import CourseLessonAttempt, CourseLessonProgress, CourseLessonRun
from app.models.curriculum import CurriculumExercise, CurriculumLesson
from app.models.user import User
from app.models.user_exercise_attempt import UserExerciseAttempt
from app.models.user_gamification import UserGamification
from app.services.targeted_practice import generate_targeted_practice

CARDS = {index: exercise.id for index, exercise in enumerate(pilot_path().modules[0].units[0].lessons[0].exercises, start=1)}
SCORED = [4, 5, 7, 8, 9, 10, 12]


@pytest.fixture
def pilot(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        seed_section_one(db)
        seed_course_pilot(db)
        user = User(email="pilot@example.com", full_name="Pilot Student", role="STUDENT")
        other = User(email="legacy@example.com", full_name="Legacy Student", role="STUDENT")
        db.add_all([user, other])
        db.commit()
        monkeypatch.setattr(settings, "COURSE_PILOT_STUDENT_IDS", frozenset({user.id}))
        yield db, user, other


def answer(db, user, card, given, errors=()):
    payload = CourseAttemptIn(exercise_id=CARDS[card], answer_given=given, input_source="on_screen", tap_errors_ms=list(errors))
    return submit_course_attempt(payload, db, user)


def counts(db):
    return db.query(UserExerciseAttempt).count(), db.query(CourseLessonAttempt).count()


def test_seeder_is_idempotent_and_leaves_legacy_learners_alone(pilot):
    db, _, other = pilot
    before = get_course(db, other)
    seed_course_pilot(db)
    assert db.query(CurriculumLesson).filter_by(id=PILOT_ID).count() == 1
    assert db.query(CurriculumExercise).filter_by(lesson_id=PILOT_ID).count() == 12
    assert get_course(db, other) == before
    drills = generate_targeted_practice(db, user_id=other.id, limit=15)
    assert drills and not {item["exercise_id"] for item in drills} & {str(value) for value in CARDS.values()}


@pytest.mark.parametrize("card", [1, 2, 3, 6, 11])
def test_explore_and_guided_cards_write_nothing(pilot, card):
    db, user, _ = pilot
    with pytest.raises(HTTPException) as refused:
        answer(db, user, card, "C4")
    assert refused.value.status_code == 422 and counts(db) == (0, 0)


def test_single_answer_writes_once_and_a_retry_returns_the_first_verdict(pilot):
    db, user, other = pilot
    first = answer(db, user, 4, "E4")
    assert not first["is_correct"] and counts(db) == (1, 1)
    row = db.query(CourseLessonAttempt).one()
    assert (row.step, row.target_note, row.played_note, row.correct, row.lesson_id) == ("find_by_name", "D4", "E4", False, PILOT_ID)
    again = answer(db, user, 4, "D4")
    assert again["already_answered"] and not again["is_correct"] and counts(db) == (1, 1)
    with pytest.raises(HTTPException) as hidden:
        answer(db, other, 4, "D4")
    assert hidden.value.status_code == 404 and counts(db) == (1, 1)


@pytest.mark.parametrize(("played", "credit"), [
    ("C4,D4,E4", 1.0), ("C4,E4,E4", 2 / 3), ("E4,D4,C4", 1 / 3), ("D4,E4,C4", 0.0),
])
def test_pattern_writes_one_row_per_note_and_partial_credit(pilot, played, credit):
    db, user, _ = pilot
    result = answer(db, user, 9, played)
    assert result["credit"] == pytest.approx(credit) and result["is_correct"] == (credit == 1.0)
    assert counts(db) == (1, 3)
    rows = db.query(CourseLessonAttempt).order_by(CourseLessonAttempt.target_note).all()
    assert [row.target_note for row in rows] == ["C4", "D4", "E4"] and all(row.step == "pattern" for row in rows)
    with pytest.raises(HTTPException) as short:
        answer(db, user, 10, "C4,D4")
    assert short.value.status_code == 422 and counts(db) == (1, 3)


@pytest.mark.parametrize(("played", "errors", "credit"), [
    ("C4,D4,E4", [0, -250, 250], 1.0), ("C4,D4,E4", [0, 251, -400], 1 / 3), ("C4,-,E4", [10, 0, 10], 2 / 3),
])
def test_falling_phrase_needs_the_right_key_near_the_line(pilot, played, errors, credit):
    db, user, _ = pilot
    with pytest.raises(HTTPException) as untimed:
        answer(db, user, 12, "C4,D4,E4")
    assert untimed.value.status_code == 422 and counts(db) == (0, 0)
    result = answer(db, user, 12, played, errors)
    assert result["credit"] == pytest.approx(credit) and counts(db) == (1, 3)
    assert {row.step for row in db.query(CourseLessonAttempt)} == {"falling_phrase"}


@pytest.mark.parametrize(("right_singles", "patterns", "falling", "score", "passed"), [
    (4, "C4,D4,E4", "C4,D4,E4", 1000, True), (4, "C4,D4,D4", "C4,D4,E4", 905, True),
    (3, "C4,D4,D4", "C4,D4,E4", 762, True), (2, "C4,D4,D4", "-,-,-", 476, False),
])
def test_run_score_uses_partial_credit_and_saves_only_a_run(pilot, right_singles, patterns, falling, score, passed):
    db, user, _ = pilot
    for index, card in enumerate([4, 5, 7, 8]):
        target = {4: "D4", 5: "C4", 7: "E4", 8: "D4"}[card]
        answer(db, user, card, target if index < right_singles else "A4")
    answer(db, user, 9, patterns)
    answer(db, user, 10, patterns)
    answer(db, user, 12, falling, [0, 0, 0])
    result = complete_course_lesson(PILOT_SLUG, LessonCompleteIn(), db, user)
    assert (result["score"], result["passed"], result["xp_awarded"]) == (score, passed, 0)
    assert db.query(CourseLessonRun).filter_by(lesson_id=PILOT_ID).count() == 1
    assert db.query(CourseLessonProgress).count() == db.query(UserGamification).count() == 0
    # The next run starts empty: old answers no longer count.
    with pytest.raises(HTTPException) as fresh:
        complete_course_lesson(PILOT_SLUG, LessonCompleteIn(), db, user)
    assert fresh.value.status_code == 409


def test_run_needs_every_scored_card(pilot):
    db, user, _ = pilot
    for card in SCORED[:-1]:
        answer(db, user, card, "C4,D4,E4" if card in (9, 10) else "C4", [0, 0, 0] if card == 12 else ())
    with pytest.raises(HTTPException) as incomplete:
        complete_course_lesson(PILOT_SLUG, LessonCompleteIn(), db, user)
    assert incomplete.value.status_code == 409 and db.query(CourseLessonRun).count() == 0


def test_credit_migration_upgrade_downgrade_upgrade():
    script = Path(__file__).parents[3] / "alembic/versions/q8d9e0f1a2b3_exercise_attempt_credit.py"
    migration = run_path(str(script))
    with create_engine("sqlite://").begin() as conn:
        conn.execute(text("CREATE TABLE user_exercise_attempts (id INTEGER PRIMARY KEY, correct BOOLEAN)"))
        conn.execute(text("INSERT INTO user_exercise_attempts VALUES (1, 1)"))
        with Operations.context(MigrationContext.configure(conn)):
            migration["upgrade"]()
            conn.execute(text("UPDATE user_exercise_attempts SET credit = 0.5"))
            with pytest.raises(RuntimeError):
                migration["downgrade"]()
            conn.execute(text("UPDATE user_exercise_attempts SET credit = NULL"))
            migration["downgrade"]()
            assert "credit" not in {col["name"] for col in inspect(conn).get_columns("user_exercise_attempts")}
            migration["upgrade"]()
            assert conn.execute(text("SELECT credit FROM user_exercise_attempts")).scalars().all() == [None]
