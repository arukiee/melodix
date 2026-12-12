from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.practice import create_adaptive_practice
from app.api.progress_mistakes import progress_mistakes
from app.core.database import Base
from app.models.course_lesson import CourseLessonAttempt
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


def test_mistakes_rank_notes_after_three_attempts():
    db, user, c, d = setup_db()
    for _ in range(3):
        db.add(CourseLessonAttempt(user_id=user.id, lesson_id=c.id, step="find", target_note="C4", played_note="D4", correct=False))
    db.add(CourseLessonAttempt(user_id=user.id, lesson_id=d.id, step="find", target_note="D4", played_note="D4", correct=True))
    db.commit()
    result = progress_mistakes(db, user)
    assert result["weakest_notes"][0]["note"] == "C4"
    assert result["confusions"][0] == {"target": "C4", "played": "D4", "count": 3}


def test_adaptive_practice_uses_weak_notes_and_mastered_confidence_rounds():
    db, user, c, d = setup_db()
    for _ in range(3):
        db.add(CourseLessonAttempt(user_id=user.id, lesson_id=c.id, step="find", target_note="C4", played_note="D4", correct=False))
        db.add(CourseLessonAttempt(user_id=user.id, lesson_id=d.id, step="find", target_note="D4", played_note="D4", correct=True))
    db.commit()
    result = create_adaptive_practice(db, user)
    assert len(result["rounds"]) == 10
    assert [item["target_note"] for item in result["rounds"][:7]] == ["C4"] * 7
    assert [item["target_note"] for item in result["rounds"][7:]] == ["D4"] * 3
