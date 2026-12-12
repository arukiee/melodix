from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models.course_learning import CourseAttempt, CourseConfusionPair, CourseLearnerItem
from app.models.curriculum import CurriculumExercise, CurriculumLesson, CurriculumUnit, CurriculumModule, LearningPath
from app.models.user import User
from app.services.targeted_practice import generate_targeted_practice


def test_targeted_practice_balances_buckets_and_is_deterministic():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(email="targeted@example.com", full_name="Targeted", role="STUDENT")
    path = LearningPath(title="Path", slug="targeted-path")
    module = CurriculumModule(title="Module", slug="targeted-module", path=path)
    unit = CurriculumUnit(title="Unit", slug="targeted-unit", module=module)
    lesson = CurriculumLesson(title="Lesson", slug="targeted-lesson", unit=unit)
    db.add_all([user, path, module, unit, lesson])
    db.flush()
    exercises = []
    for index in range(10):
        key = chr(ord("A") + index)
        exercise = CurriculumExercise(
            title=key,
            lesson=lesson,
            exercise_type="EAR_FIRST",
            content={
                "concept": {"note": f"{key}4", "pitch_class": key},
                "stages": [{"type": "listen_and_identify"}, {"type": "find_and_play"}],
            },
        )
        exercises.append(exercise)
        db.add(exercise)
        db.add(CourseLearnerItem(
            user_id=user.id,
            item_key=key,
            category="note",
            mastery=0.2 if index < 6 else 0.9,
            box=1,
            due_at=datetime.now(timezone.utc) - timedelta(days=1) if 6 <= index < 8 else datetime.now(timezone.utc) + timedelta(days=1),
            correct_count=0,
            incorrect_count=1 if index < 6 else 0,
            slow_count=0,
            hint_count=0,
        ))
    db.flush()
    db.add(CourseConfusionPair(
        user_id=user.id,
        expected_item="D",
        answered_item="E",
        count=4,
        last_seen_at=datetime.now(timezone.utc),
    ))
    db.add(CourseAttempt(
        user_id=user.id,
        lesson_id=lesson.id,
        exercise_id=exercises[3].id,
        item_key="D",
        exercise_type="EAR_FIRST",
        input_source="on_screen",
        expected_answer="D",
        given_answer="E",
        actual_notes=[],
        is_correct=False,
        hints_used=0,
        replays_used=0,
        error_type="identified_wrong",
    ))
    db.commit()

    first = generate_targeted_practice(db, user_id=user.id, seed=7, limit=10)
    second = generate_targeted_practice(db, user_id=user.id, seed=7, limit=10)
    assert first == second
    assert 8 <= len(first) <= 15
    reasons = [item["reason"] for item in first]
    assert reasons.count("Weak or recent error") == 6
    assert reasons.count("Due for review") == 2
    assert reasons.count("Keep strong") == 2
    assert any(item["exercise_type"] == "listen_and_identify" for item in first if item["title"] == "D")


def test_targeted_practice_fallback_for_new_learner():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(email="new@example.com", full_name="New", role="STUDENT")
    path = LearningPath(title="Path", slug="new-path")
    module = CurriculumModule(title="Module", slug="new-module", path=path)
    unit = CurriculumUnit(title="Unit", slug="new-unit", module=module)
    lesson = CurriculumLesson(title="Lesson", slug="new-lesson", unit=unit)
    db.add_all([user, path, module, unit, lesson])
    db.flush()
    for index in range(8):
        db.add(CurriculumExercise(
            title=f"Starter {index}",
            lesson=lesson,
            content={"concept": {"note": f"C{index}", "pitch_class": "C"}},
        ))
    db.commit()
    result = generate_targeted_practice(db, user_id=user.id, seed=1)
    assert len(result) == 8
    assert all(item["reason"] == "Start with the current lesson" for item in result)
