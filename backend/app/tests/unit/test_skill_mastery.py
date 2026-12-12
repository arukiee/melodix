from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.course import recommended_review
from app.core.database import Base
from app.db.seed_section_one import seed_section_one
from app.models.course_lesson import CourseLessonAttempt
from app.models.curriculum import CurriculumLesson
from app.models.practice_note_result import PracticeNoteResult
from app.models.user import User
from app.models.user_exercise_attempt import UserExerciseAttempt
from app.services.student_summary import skill_mastery


NOW = datetime(2026, 12, 13, tzinfo=timezone.utc)


@pytest.fixture
def student():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        seed_section_one(db)
        user = User(email="mastery@example.com", full_name="Mastery Student", role="STUDENT")
        db.add(user)
        db.commit()
        yield db, user


def answer(db, user, correct, when=NOW, slug="s1-u1-drills", target="C4", step="find"):
    lesson = db.query(CurriculumLesson).filter_by(slug=slug).one()
    db.add(CourseLessonAttempt(user_id=user.id, lesson_id=lesson.id, target_note=target,
                               step=step, correct=correct, created_at=when))
    return lesson


@pytest.mark.parametrize(("days", "expected", "level"), [
    (0, 0.9, "Mastered"), (30, 0.45, "Learning"), (60, 0.225, "Learning"),
])
def test_decay(student, days, expected, level):
    db, user = student
    last = NOW - timedelta(days=days)
    for i in range(10):
        answer(db, user, i < 9, last)
    skill = skill_mastery(db, user.id, NOW)["C4"]
    assert skill["strength"] == pytest.approx(expected)
    assert skill["last_answered"] == last
    assert skill["level"] == level
    assert skill["review_due"] == (days != 0)


@pytest.mark.parametrize(("correct", "count", "level", "due"), [
    (0, 4, "not enough data", False), (0, 5, "Learning", True),
    (5, 5, "Practising", False), (4, 7, "Learning", True),
    (5, 7, "Practising", False), (7, 10, "Practising", False),
])
def test_review_threshold(student, correct, count, level, due):
    db, user = student
    for i in range(count):
        answer(db, user, i < correct)
    skill = skill_mastery(db, user.id, NOW)["C4"]
    assert (skill["answer_count"], skill["level"], skill["review_due"]) == (count, level, due)


@pytest.mark.parametrize("count", [20, 25])
def test_last_twenty_answers_across_sources(student, count):
    db, user = student
    for i in range(count):
        when = NOW - timedelta(minutes=i)
        if i % 2:
            answer(db, user, i < 20, when, step="placement")
        else:
            db.add(PracticeNoteResult(user_id=user.id, expected_pitch=60,
                                      result_type="early" if i < 20 else "correct", created_at=when))
    skill = skill_mastery(db, user.id, NOW)["C4"]
    assert (skill["answer_count"], skill["accuracy"], skill["strength"]) == (20, 0.5, 0.5)


def test_rhythm_placement_and_course_answers_map_once_to_each_drill(student, monkeypatch):
    db, user = student
    labels = {
        "s1-u3-drills": "Unit 3 rhythm: quarter notes",
        "s1-u4-drills": "Unit 4 rhythm: half notes",
        "s1-u8-drills": "Unit 8 rhythm: eighth notes",
        "s1-u9-drills": "Unit 9 rhythm: rests",
    }
    for slug in labels:
        lesson = answer(db, user, False, slug=slug, target="rhythm", step="rhythm_tap")
        db.add(UserExerciseAttempt(user_id=user.id, exercise_id=lesson.exercises[0].id,
                                   skill_key="rhythm_tap:legacy", correct=False, attempted_at=NOW))
        for _ in range(4):
            answer(db, user, True, slug=slug, target="rhythm", step="placement")
        answer(db, user, True, slug=slug, step="pitch_order")
    answer(db, user, False, slug="s1-u9-song", target="rhythm", step="placement")
    answer(db, user, True, slug="s1-u9-drills", target="G4", step="placement")
    db.add(PracticeNoteResult(user_id=user.id, expected_pitch=60, result_type="correct", created_at=NOW))
    db.add(PracticeNoteResult(user_id=user.id, expected_pitch=72, result_type="correct", created_at=NOW))

    skills = skill_mastery(db, user.id, NOW)
    assert skills.keys() == labels.keys() | {"G4", "C4", "C5"}
    for slug, label in labels.items():
        assert (skills[slug]["label"], skills[slug]["answer_count"], skills[slug]["accuracy"]) == (label, 5, 0.8)
    assert skills["G4"]["answer_count"] == skills["C4"]["answer_count"] == skills["C5"]["answer_count"] == 1

    for _ in range(2):
        answer(db, user, False, slug="s1-u9-drills", target="rhythm", step="rhythm_tap")
    monkeypatch.setattr("app.api.course.skill_mastery", lambda db, uid, now: skill_mastery(db, uid, NOW))
    reviews = recommended_review(db, user)
    assert [(row["skill_key"], row["lesson_slug"], row["label"]) for row in reviews] == [
        ("s1-u9-drills", "s1-u9-drills", labels["s1-u9-drills"]),
    ]
