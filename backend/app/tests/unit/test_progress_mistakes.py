from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.course import LessonAttemptIn, log_lesson_attempt
from app.api.practice import create_adaptive_practice
from app.api.progress_mistakes import progress_mistakes
from app.core.database import Base
from app.models.course_lesson import CourseLessonAttempt, CourseLessonProgress
from app.models.curriculum import CurriculumExercise, CurriculumLesson, CurriculumModule, CurriculumUnit, LearningPath
from app.models.user import User


def setup_db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(email="student@example.com", full_name="Student", role="STUDENT")
    path = LearningPath(title="Course", slug="ear-first-piano-foundations", is_published=True)
    module = CurriculumModule(title="Unit", slug="unit", path=path)
    unit = CurriculumUnit(title="Unit", slug="unit", module=module)
    c = CurriculumLesson(title="C", slug="hear-c", unit=unit, display_order=1)
    d = CurriculumLesson(title="D", slug="hear-d", unit=unit, display_order=2)
    CurriculumExercise(title="C exercise", lesson=c, content={"concept": {"note": "C4"}})
    CurriculumExercise(title="D exercise", lesson=d, content={"concept": {"note": "D4"}})
    db.add_all([user, path, module, unit, c, d])
    db.commit()
    return db, user, c, d


def test_mistakes_rank_review_due_notes_by_strength():
    db, user, c, d = setup_db()
    for index in range(5):
        db.add(CourseLessonAttempt(user_id=user.id, lesson_id=c.id, step="find", target_note="C4",
                                   played_note="D4", correct=index < 2))
        db.add(CourseLessonAttempt(user_id=user.id, lesson_id=d.id, step="find", target_note="D4",
                                   played_note="D4", correct=True,
                                   created_at=datetime.now(timezone.utc) - timedelta(days=60)))
    for _ in range(4):
        db.add(CourseLessonAttempt(user_id=user.id, lesson_id=c.id, step="find", target_note="E4", correct=False))
    result = progress_mistakes(db, user)
    assert result["minimum_attempts"] == 5
    assert [item["note"] for item in result["weakest_notes"]] == ["D4", "C4"]
    assert result["weakest_notes"][0]["strength"] == pytest.approx(0.25)
    assert result["weakest_notes"][0]["accuracy"] == 1
    assert result["confusions"][0] == {"target": "C4", "played": "D4", "count": 3}


def test_adaptive_empty_when_no_notes_are_due():
    db, user, *_ = setup_db()
    assert create_adaptive_practice(db, user)["rounds"] == []


def test_adaptive_practice_uses_weak_notes_and_mastered_confidence_rounds():
    db, user, c, d = setup_db()
    for _ in range(5):
        db.add(CourseLessonAttempt(user_id=user.id, lesson_id=c.id, step="find", target_note="C4", played_note="D4", correct=False))
    for _ in range(9):
        db.add(CourseLessonAttempt(user_id=user.id, lesson_id=d.id, step="find", target_note="D4", played_note="D4", correct=True))
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=c.id, status="completed"))
    db.commit()
    with pytest.raises(HTTPException) as exc:
        create_adaptive_practice(db, user)
    assert exc.value.status_code == 422
    db.add(CourseLessonAttempt(user_id=user.id, lesson_id=d.id, step="find", target_note="D4", played_note="D4", correct=True))
    result = create_adaptive_practice(db, user)
    assert len(result["rounds"]) == 10
    assert [item["target_note"] for item in result["rounds"][:7]] == ["C4"] * 7
    assert [item["target_note"] for item in result["rounds"][7:]] == ["D4"] * 3


def test_adaptive_rounds_use_section_one_lessons_whose_answers_save():
    db = sessionmaker(bind=create_engine("sqlite://"))()
    Base.metadata.create_all(db.get_bind())
    user = User(email="s1@example.com", full_name="Student", role="STUDENT")
    path = LearningPath(title="Section 1", slug="section-one-foundations", is_published=True)
    module = CurriculumModule(title="Section", slug="section-one", path=path)
    unit = CurriculumUnit(title="Unit 1", slug="u1", module=module)
    lessons = [CurriculumLesson(title=slug, slug=slug, unit=unit, display_order=order)
               for order, slug in enumerate(["s1-u1-drills", "s1-u2-drills", "s1-u3-drills"], 1)]
    for lesson, note, midi in zip(lessons, ["C4", "D4", "E4"], [60, 62, 64]):
        CurriculumExercise(title=note, lesson=lesson, exercise_type="locate_note",
                           content={"concept": {"kind": "locate_note", "target_note": note, "target_midi": midi}})
    db.add_all([user, path, module, unit, *lessons])
    db.commit()
    c, d, e = lessons
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=c.id, status="completed"))
    for _ in range(10):
        db.add(CourseLessonAttempt(user_id=user.id, lesson_id=c.id, step="find", target_note="C4", played_note="C4", correct=True))
    for _ in range(5):
        db.add(CourseLessonAttempt(user_id=user.id, lesson_id=d.id, step="find", target_note="D4", played_note="E4", correct=False))
        # E4 played in a song before its lesson unlocked: no round may point at the locked lesson.
        db.add(CourseLessonAttempt(user_id=user.id, lesson_id=e.id, step="find", target_note="E4", played_note="C4", correct=False))
    db.commit()

    rounds = create_adaptive_practice(db, user)["rounds"]

    assert {(item["target_note"], item["lesson_slug"]) for item in rounds} == {("D4", "s1-u2-drills"), ("C4", "s1-u1-drills")}
    before = db.query(CourseLessonAttempt).count()
    saved = log_lesson_attempt(rounds[0]["lesson_slug"], LessonAttemptIn(step=rounds[0]["step"], played_note="D4"), db, user)
    assert saved["correct"] is True
    assert db.query(CourseLessonAttempt).count() == before + 1
