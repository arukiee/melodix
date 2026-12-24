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


def test_path_read_preserves_legacy_unlocks_and_uses_first_unfinished_lesson(student):
    from app.api.course import get_course, get_course_lesson
    from app.models.course_lesson import CourseLessonProgress

    db, user = student
    path = get_course(db, user)
    assert path["new_learner"] and not path["review_list"]
    assert path["continue_target"] == {"href": "/course/lessons/s1-u1-drills", "label": "Start Unit 1: Hot Cross Buns"}
    assert db.query(CourseLessonProgress).count() == 0
    unit = path["modules"][0]["units"][0]
    assert [lesson["state"] for lesson in unit["lessons"]] == ["current", "locked"]
    assert unit["lessons"][1]["locked_by"] == "Unit 1 drills"

    lessons = {l.slug: l for l in db.query(CurriculumLesson)}
    for slug, status, score, stars in [
        ("s1-u1-drills", "completed", 500, 0),
        ("s1-u1-song", "completed", 700, 1),
        ("s1-u2-drills", "completed", None, 0),
        ("s1-u3-drills", "available", None, 0),
    ]:
        db.add(CourseLessonProgress(user_id=user.id, lesson_id=lessons[slug].id, status=status,
                                    best_score=score, stars=stars, attempts=int(score is not None),
                                    placed_at=NOW if slug == "s1-u2-drills" else None))
    path = get_course(db, user)
    u1, u2, u3 = path["modules"][0]["units"][:3]
    assert [lesson["state"] for lesson in u1["lessons"]] == ["completed", "passed"]
    assert u1["passed_count"] == u2["passed_count"] == 1
    assert u1["lessons"][1]["stars"] == 1
    assert [lesson["state"] for lesson in u2["lessons"]] == ["passed", "current"]
    assert [lesson["state"] for lesson in u3["lessons"]] == ["available", "locked"]
    assert path["continue_target"]["href"] == "/course/lessons/s1-u2-song"
    assert get_course_lesson("s1-u2-song", db, user)["status"] == "available"
    assert get_course_lesson("s1-u3-drills", db, user)["status"] == "available"


def test_path_prioritizes_review_once_per_local_day_and_marks_opened_passes(student, monkeypatch):
    from fastapi import HTTPException
    from app.api.course import ReviewAnswerIn, answer_review, get_course, start_review
    from app.models.course_lesson import CourseLessonProgress

    class Clock(datetime):
        instant = NOW

        @classmethod
        def now(cls, tz=None):
            return cls.instant.astimezone(tz) if tz else cls.instant.replace(tzinfo=None)

    monkeypatch.setattr("app.api.course.datetime", Clock)
    monkeypatch.setattr("jose.jwt.datetime", Clock)
    db, user = student
    for unit, note, minimum in [(1, "C4", 8), (2, "D4", 8), (3, "rhythm", 8), (5, "E4", 4)]:
        for _ in range(minimum):
            lesson = answer(db, user, False, NOW - timedelta(days=21), f"s1-u{unit}-drills", note,
                            "rhythm_tap" if note == "rhythm" else "find")
        if unit in {1, 2}:
            db.add(CourseLessonProgress(user_id=user.id, lesson_id=lesson.id, status="completed", best_score=600 if unit == 1 else None,
                                        attempts=int(unit == 1), placed_at=NOW if unit == 2 else None))
    path = get_course(db, user, -330)
    assert path["continue_target"] == {"href": "/course/review", "label": "Review 3 weak skills"}
    u1, u2, u3, _, u5 = path["modules"][0]["units"][:5]
    assert u1["lessons"][0]["review_due"] and not u1["lessons"][1]["review_due"]
    assert not u2["lessons"][0]["review_due"] and not u3["lessons"][0]["review_due"]
    assert u5["lessons"][0]["skill_level"] == "not enough data"

    plan = start_review(db, user)
    with pytest.raises(HTTPException) as skipped:
        answer_review(ReviewAnswerIn(token=plan["token"], index=1), db, user)
    assert skipped.value.status_code == 409
    for index, round_data in enumerate(plan["rounds"]):
        is_rhythm = round_data["target"] == "rhythm"
        errors = [0 for beat in round_data.get("payload", {}).get("pattern_beats", []) if beat is not None]
        payload = ReviewAnswerIn(token=plan["token"], index=index,
                                 played_note="out of time" if is_rhythm else round_data["target"], tap_errors_ms=errors)
        assert answer_review(payload, db, user)["correct"]
        assert answer_review(payload, db, user)["correct"]
        if index < len(plan["rounds"]) - 1:
            assert get_course(db, user, -330)["continue_target"]["href"] == "/course/review"
    assert db.query(CourseLessonAttempt).filter_by(step="review_complete").count() == 1
    assert db.query(CourseLessonAttempt).count() == 28 + len(plan["rounds"])
    assert db.query(UserExerciseAttempt).count() == 0
    Clock.instant = NOW + timedelta(hours=1)
    result = get_course(db, user, -330)
    assert result["continue_target"]["href"] == "/course/lessons/s1-u1-song"
    assert len(result["review_list"]) == 3
    Clock.instant = NOW + timedelta(hours=19)
    assert get_course(db, user, -330)["continue_target"]["href"] == "/course/review"


def test_finished_path_reviews_or_links_to_songs(student):
    from app.api.course import ReviewAnswerIn, answer_review, get_course, start_review
    from app.models.course_lesson import CourseLessonProgress

    db, user = student
    for lesson in db.query(CurriculumLesson):
        db.add(CourseLessonProgress(user_id=user.id, lesson_id=lesson.id, status="completed", best_score=600))
    result = get_course(db, user)
    assert result["continue_target"] == {"href": "/library", "label": "Section 1 complete"}
    assert all(node["state"] == "passed" for unit in result["modules"][0]["units"] for node in unit["lessons"])
    for _ in range(5):
        answer(db, user, False)
    assert get_course(db, user)["continue_target"] == {"href": "/course/review", "label": "Review 1 weak skill"}
    plan = start_review(db, user)
    assert plan["rounds"]
    for index, item in enumerate(plan["rounds"]):
        answer_review(ReviewAnswerIn(token=plan["token"], index=index, played_note=item["target"]), db, user)
    assert get_course(db, user)["continue_target"]["href"] == "/library"
