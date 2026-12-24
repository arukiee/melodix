from datetime import datetime, timezone
from pathlib import Path
from runpy import run_path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from app.api.course import (
    CourseAttemptIn, LessonCompleteIn, ReviewAnswerIn, answer_placement, answer_review, complete_course_lesson,
    get_course, get_course_lesson, get_gamification, start_placement, start_review, submit_course_attempt,
    LessonAttemptIn, log_lesson_attempt, recommended_review, save_course_note_results, targeted_practice,
)
from app.api.practice import create_adaptive_practice
from app.api.student_progress import get_stats
from app.api.teacher import _next_course_lesson, get_student_detail, get_teacher_dashboard, list_teacher_students
from app.core.config import settings
from app.core.database import Base
from app.db.seed_section_one import seed_section_one
from app.db.course_pilot import PILOT_HREF, PILOT_SLUG
from app.models.course_learning import CourseAttempt
from app.models.course_lesson import CourseLessonAttempt, CourseLessonProgress, CourseLessonRun
from app.models.curriculum import CurriculumLesson
from app.models.discovery import ClassMembership, Classroom
from app.models.practice_note_result import PracticeNoteResult
from app.models.user import User
from app.models.user_exercise_attempt import UserExerciseAttempt
from app.models.user_gamification import UserGamification
from app.schemas.user import UserWithProfile
from app.services.student_summary import skill_mastery, student_summary


@pytest.fixture
def learner():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        seed_section_one(db)
        user = User(email="placement@example.com", full_name="Placement Student", role="STUDENT")
        db.add(user)
        db.commit()
        yield db, user


def take_check(db, user, miss=None):
    plan = start_placement(db, user)
    for index, question in enumerate(plan["rounds"]):
        target = question["target"]
        wrong = question["unit"] == miss
        taps = [-40, 0, 100] if not wrong else [-101, 0, 0]
        answer = ReviewAnswerIn(token=plan["token"], index=index, played_note="A4" if wrong else target, tap_errors_ms=taps)
        result = answer_placement(answer, db, user)
        assert answer_placement(answer, db, user) == result
        if result["start_unit"] is not None:
            return result
    pytest.fail("Placement did not finish")


def placed_slugs(db, user):
    return {slug for slug, in db.query(CurriculumLesson.slug).join(
        CourseLessonProgress, CourseLessonProgress.lesson_id == CurriculumLesson.id
    ).filter(CourseLessonProgress.user_id == user.id, CourseLessonProgress.placed_at.isnot(None))}


def test_unit_one_is_private_and_introduces_sounds_before_patterns(learner, monkeypatch):
    db, user = learner
    other = User(email="other@example.com", full_name="Other", role="STUDENT")
    db.add(other)
    db.commit()
    legacy = get_course(db, other)
    first = get_course_lesson("s1-u1-drills", db, other)
    assert get_course(db, user) == legacy
    assert "course_preview" not in UserWithProfile.model_validate(other).model_dump()
    monkeypatch.setattr(settings, "COURSE_PILOT_STUDENT_IDS", frozenset({user.id}))
    assert UserWithProfile.model_validate(user).model_dump()["course_preview"] == PILOT_HREF
    assert get_course(db, other) == legacy
    assert get_course_lesson("s1-u1-drills", db, other) == first
    for student, slug in [(user, first["slug"]), (other, PILOT_SLUG)]:
        with pytest.raises(HTTPException) as denied:
            get_course_lesson(slug, db, student)
        assert denied.value.status_code == 404

    path = get_course(db, user)
    assert path["preview"] and not path["placement_available"]
    assert path["continue_target"]["href"] == PILOT_HREF
    assert _next_course_lesson(db, user.id)["slug"] == PILOT_SLUG
    lesson = get_course_lesson(PILOT_SLUG, db, user)
    assert lesson["lesson_type"] == "preview" and "scoring" not in lesson
    exercises = lesson["exercises"]
    assert [x["order_index"] for x in exercises] == list(range(1, 13))
    assert len({x["id"] for x in exercises}) == 12
    assert [x["id"] for x in exercises] == [x["id"] for x in path["modules"][0]["units"][0]["lessons"][0]["exercises"]]
    cards = [x["payload"] for x in exercises]
    assert [x["kind"] for x in cards] == [
        "explore", "find_by_name", "explore", "find_by_name", "find_by_sound", "explore",
        "find_by_name", "name_by_sound", "pattern", "pattern", "falling_phrase", "falling_phrase",
    ]
    assert [x["target_note"] for x in cards[:8]] == ["C4", "C4", "D4", "D4", "C4", "E4", "E4", "D4"]
    known = set()
    for card in cards:
        if card["mode"] == "explore":
            known.add(card["target_note"])
        assert set(card.get("keys", []) + card.get("options", []) + card.get("notes", [])) <= known
    assert known == {"C4", "D4", "E4"}
    assert cards[2]["notes"] == ["C4", "C4", "D4", "D4"]
    assert not cards[4]["show_labels"] and "C4" not in cards[4]["prompt"]
    assert [x.get("cue") for x in cards[8:10]] == ["shown", "heard"]
    assert [x["mode"] for x in cards[8:]] == ["scored", "scored", "guided", "scored"]
    assert [x.get("count_in_beats") for x in cards[8:]] == [None, None, 4, 4]
    assert all(x["notes"] == ["C4", "D4", "E4"] and x["beats"] == [1, 1, 1] and x["tempo_bpm"] == 60
               for x in cards[8:])
    assert not db.query(CurriculumLesson).filter_by(slug=PILOT_SLUG).first()


def test_preview_is_read_only_even_with_old_progress_and_open_plans(learner, monkeypatch):
    db, user = learner
    for _ in range(5):
        take_check(db, user, miss=1)
    before = get_course(db, user)
    review = start_review(db, user)
    check = start_placement(db, user)
    assert before["review_list"] and review["rounds"]
    old = get_course_lesson("s1-u1-drills", db, user)
    tables = (CourseAttempt, CourseLessonAttempt, UserExerciseAttempt, PracticeNoteResult,
              CourseLessonProgress, CourseLessonRun, UserGamification)
    counts = [db.query(model).count() for model in tables]
    with monkeypatch.context() as scoped:
        scoped.setattr(settings, "COURSE_PILOT_STUDENT_IDS", frozenset({user.id}))
        assert get_course(db, user)["review_list"] == recommended_review(db, user) == []
        assert start_review(db, user) == {"token": None, "rounds": [], "preview_href": PILOT_HREF}
        adaptive = create_adaptive_practice(db, user)
        assert adaptive["rounds"] == [] and adaptive["preview_href"] == PILOT_HREF
        assert targeted_practice(db, user)["items"] == []
        for action, args in [
            (start_placement, ()),
            (answer_placement, (ReviewAnswerIn(token=check["token"], index=0),)),
            (answer_review, (ReviewAnswerIn(token=review["token"], index=0),)),
            (submit_course_attempt, (CourseAttemptIn(exercise_id=old["exercise_id"], input_source="on_screen"),)),
            (log_lesson_attempt, (PILOT_SLUG, LessonAttemptIn(step="find", played_note="C4"))),
            (save_course_note_results, (user.id, [])),
        ]:
            with pytest.raises(HTTPException) as denied:
                action(*args, db, user)
            assert denied.value.status_code == 403
        with pytest.raises(HTTPException) as unanswered:  # Step 2: the pilot run can finish, but only once answered
            complete_course_lesson(PILOT_SLUG, LessonCompleteIn(), db, user)
        assert unanswered.value.status_code == 409
    assert [db.query(model).count() for model in tables] == counts
    assert get_course(db, user) == before
    assert get_course_lesson(old["slug"], db, user) == old


@pytest.mark.parametrize(("miss", "start_unit", "answer_count"), [(None, 9, 13), (3, 3, 5), (1, 1, 1)])
def test_placement_stops_at_first_miss_or_after_unit_eight(learner, miss, start_unit, answer_count):
    db, user = learner
    before = get_course(db, user)
    assert before["new_learner"] and before["placement_available"]
    assert before["continue_target"]["href"] == "/course/lessons/s1-u1-drills"
    assert take_check(db, user, miss)["start_unit"] == start_unit
    assert placed_slugs(db, user) == {f"s1-u{u}-{kind}" for u in range(1, start_unit) for kind in ("drills", "song")}
    path = get_course(db, user)
    assert not path["placement_available"] and path["continue_target"]["href"] == f"/course/lessons/s1-u{start_unit}-drills"
    units = path["modules"][0]["units"]
    assert units[start_unit - 1]["lessons"][0]["state"] == "current"
    assert all(node["state"] == "passed" and node["placed"] and node["stars"] == 0
               for unit in units[:start_unit - 1] for node in unit["lessons"])
    assert [unit["passed_count"] for unit in units] == [2] * (start_unit - 1) + [0] * (len(units) - start_unit + 1)
    rows = db.query(CourseLessonAttempt).all()
    assert len(rows) == answer_count and all(row.step == "placement" and row.created_at for row in rows)
    assert all(row.target_note in {"C4", "D4", "rhythm", "E4", "F4", "G4"} for row in rows)
    assert [row.correct for row in rows].count(False) == int(miss is not None)
    assert db.query(UserExerciseAttempt).count() == db.query(CourseLessonRun).count() == db.query(UserGamification).count() == 0
    for row in db.query(CourseLessonProgress):
        assert row.status == "completed" and row.completed_at is None and row.best_score is None and row.stars == row.attempts == 0


def test_placement_review_and_lesson_answers_count_once_and_only_the_lesson_scores(learner):
    db, user = learner
    for _ in range(5):
        take_check(db, user, miss=1)
    review = start_review(db, user)
    assert [item["target"] for item in review["rounds"]] == ["C4", "C4"]
    for index in range(2):
        answer = ReviewAnswerIn(token=review["token"], index=index, played_note="C4")
        assert answer_review(answer, db, user)["correct"]
        assert answer_review(answer, db, user)["correct"]
    assert db.query(UserExerciseAttempt).count() == 0

    lesson = get_course_lesson("s1-u1-drills", db, user)
    for exercise, given in zip(lesson["exercises"], ("C4", "C4", "D4")):
        submit_course_attempt(CourseAttemptIn(exercise_id=exercise["id"], answer_given=given,
                                               input_source="on_screen"), db, user)
    assert db.query(UserExerciseAttempt).count() == 3
    assert complete_course_lesson(lesson["slug"], LessonCompleteIn(), db, user)["score"] == 667
    assert student_summary(db, user.id, 0)["accuracy"] == {"answered": 10, "correct": 4, "percent": None}
    skill = skill_mastery(db, user.id, datetime.now(timezone.utc))["C4"]
    assert (skill["answer_count"], skill["accuracy"]) == (10, 0.4)


def test_placement_retake_replaces_only_placement_progress_and_keeps_history(learner):
    db, user = learner
    take_check(db, user)
    assert get_course_lesson("s1-u9-drills", db, user)["status"] == "available"
    later = db.query(CurriculumLesson).filter_by(slug="s1-u10-song").one()
    unrelated = CourseLessonProgress(user_id=user.id, lesson_id=later.id, status="available")
    db.add(unrelated)
    db.commit()
    take_check(db, user, miss=1)
    assert not placed_slugs(db, user) and unrelated.status == "available"
    assert get_course(db, user)["continue_target"]["href"].endswith("s1-u1-drills")
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u9-drills", db, user)
    assert locked.value.status_code == 403
    take_check(db, user, miss=3)
    assert placed_slugs(db, user) == {"s1-u1-drills", "s1-u1-song", "s1-u2-drills", "s1-u2-song"}
    assert db.query(CourseLessonAttempt).count() == 19


def test_placement_answers_never_score_a_run_and_retake_after_a_run_is_refused(learner):
    db, user = learner
    take_check(db, user, miss=3)
    with pytest.raises(HTTPException) as incomplete:
        complete_course_lesson("s1-u1-drills", LessonCompleteIn(score=1000), db, user)
    assert incomplete.value.detail["code"] == "run_incomplete"
    db.rollback()
    assert get_course_lesson("s1-u1-drills", db, user)["status"] == "completed"
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u1-drills").one()
    for exercise, given in zip(lesson.exercises, ("D4", "C4", "C4")):
        submit_course_attempt(CourseAttemptIn(exercise_id=exercise.id, answer_given=given, input_source="on_screen"), db, user)
    result = complete_course_lesson(lesson.slug, LessonCompleteIn(), db, user)
    assert result["score"] == 667 and result["stars"] == 1 and result["xp_awarded"] == 15
    row = db.query(CourseLessonProgress).filter_by(lesson_id=lesson.id).one()
    assert row.best_score == 667 and row.completed_at is not None
    node = get_course(db, user)["modules"][0]["units"][0]["lessons"][0]
    assert node["state"] == "passed" and not node["placed"] and node["stars"] == 1
    assert start_placement(db, user)["rounds"]  # a Unit 1 run keeps placement open
    later = db.query(CurriculumLesson).filter_by(slug="s1-u2-drills").one()
    db.query(CourseLessonProgress).filter_by(user_id=user.id, lesson_id=later.id).update(
        {"completed_at": datetime.now(timezone.utc)})
    db.commit()
    with pytest.raises(HTTPException, match="after Unit 1") as refused:
        start_placement(db, user)
    assert refused.value.status_code == 409


def test_failed_run_keeps_placement_without_a_completion(learner):
    db, user = learner
    take_check(db, user, miss=3)
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u1-drills").one()
    for exercise in lesson.exercises:
        submit_course_attempt(CourseAttemptIn(exercise_id=exercise.id, answer_given="D4", input_source="on_screen"), db, user)
    result = complete_course_lesson(lesson.slug, LessonCompleteIn(), db, user)
    assert result["placement_kept"] and result["score"] == 0 and result["next_unlocked"]
    assert student_summary(db, user.id, 0)["completed_lessons"] == 0


def test_unit_one_drill_answers_keep_the_offer(learner):
    db, user = learner
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u1-drills").one()
    submit_course_attempt(CourseAttemptIn(exercise_id=lesson.exercises[0].id, answer_given="C4", input_source="on_screen"), db, user)
    assert get_course(db, user)["placement_available"]
    assert start_placement(db, user)["rounds"]


def test_placement_records_alone_do_not_change_stats_xp_quests_or_streak(learner):
    db, user = learner
    before = get_gamification(db, user, 0)
    lessons = db.query(CurriculumLesson).filter(CurriculumLesson.slug.in_(("s1-u1-drills", "s1-u1-song"))).all()
    db.add_all(CourseLessonProgress(user_id=user.id, lesson_id=lesson.id, status="completed",
                                   placed_at=datetime.now(timezone.utc)) for lesson in lessons)
    db.commit()
    summary = student_summary(db, user.id, 0)
    assert summary["completed_lessons"] == summary["streak"] == summary["total_xp"] == 0
    assert summary["placed_lessons"] == 2 and get_gamification(db, user, 0) == before


def test_placement_answers_feed_stats_mastery_and_streak_but_not_lesson_counts(learner):
    db, user = learner
    take_check(db, user, miss=3)
    stats = get_stats(0, db, user)
    assert stats.completed_lessons == stats.total_xp == 0
    assert stats.streak == 1 and stats.accuracy_answers == 5
    skills = skill_mastery(db, user.id, datetime.now(timezone.utc))
    assert [(skills[note]["answer_count"], skills[note]["level"]) for note in ("C4", "D4", "s1-u3-drills")] == [
        (2, "not enough data"), (2, "not enough data"), (1, "not enough data"),
    ]
    assert all(not quest["progress"] for quest in get_gamification(db, user, 0)["quests"])


@pytest.mark.parametrize("surface", ["dashboard", "list", "student"])
def test_teacher_surfaces_exclude_placed_lessons_from_completed_counts(learner, surface):
    db, user = learner
    take_check(db, user, miss=3)
    teacher = User(email="placement-teacher@example.com", full_name="Placement Teacher", role="TEACHER")
    db.add(teacher)
    db.flush()
    room = Classroom(name="Placement test", join_code="PLTEST", teacher_id=teacher.id)
    db.add(room)
    db.flush()
    db.add(ClassMembership(class_id=room.id, user_id=user.id, status="active"))
    db.commit()
    if surface == "dashboard":
        assert get_teacher_dashboard(db, teacher).students[0].lesson == "0 lessons done"
    elif surface == "list":
        assert list_teacher_students(None, db, teacher)[0].lesson == "0 lessons done"
    else:
        detail = get_student_detail(user.id, db, teacher)
        assert detail.lessonsCompleted == 0 and detail.lessonsPlaced == 4
        assert detail.nextLesson["slug"] == "s1-u3-drills"


def test_placement_migration_upgrade_downgrade_upgrade():
    script = Path(__file__).parents[3] / "alembic/versions/n5a6b7c8d9e0_add_lesson_placed_at.py"
    migration = run_path(str(script))
    with create_engine("sqlite://").begin() as conn:
        conn.execute(text("CREATE TABLE course_lesson_progress (id INTEGER PRIMARY KEY, status TEXT, completed_at DATETIME)"))
        with Operations.context(MigrationContext.configure(conn)):
            migration["upgrade"]()
            conn.execute(text(
                "INSERT INTO course_lesson_progress VALUES "
                "(1, 'completed', NULL, '2026-12-13'), (2, 'completed', '2026-12-13', '2026-12-13')"
            ))
            migration["downgrade"]()
            assert "placed_at" not in {col["name"] for col in inspect(conn).get_columns("course_lesson_progress")}
            assert conn.execute(text("SELECT status FROM course_lesson_progress ORDER BY id")).scalars().all() == [
                "locked", "completed",
            ]
            migration["upgrade"]()
            assert conn.execute(text("SELECT placed_at FROM course_lesson_progress")).scalars().all() == [None, None]


def test_experience_does_not_place_a_new_learner_or_change_their_goal(learner):
    from app.api.users import complete_onboarding
    from app.schemas.user import ProfileUpdate

    db, user = learner
    complete_onboarding(ProfileUpdate(skill_level="Advanced", daily_practice_goal=10), db, user)
    db.expire_all()
    assert get_course(db, user)["continue_target"]["href"].endswith("s1-u1-drills")
    stats = get_stats(0, db, user)
    assert (stats.practice_minutes_today, stats.daily_goal_minutes) == (0, 10)
    take_check(db, user, miss=2)
    db.expire_all()
    assert get_course(db, user)["continue_target"]["href"].endswith("s1-u2-drills")
    assert get_stats(0, db, user).daily_goal_minutes == 10
