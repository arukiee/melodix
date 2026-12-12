from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.api.course import LessonAttemptIn, LessonCompleteIn, complete_course_lesson, log_lesson_attempt
from app.models.curriculum import CurriculumExercise, CurriculumLesson, CurriculumModule, CurriculumUnit, LearningPath
from app.models.course_lesson import CourseLessonAttempt
from app.models.user import User
from app.models.user_gamification import UserGamification
from app.services.gamification import ensure_gamification, stars_for_score, update_quests


def test_song_score_star_thresholds():
    assert [stars_for_score(score) for score in (599, 600, 800, 950)] == [0, 1, 2, 3]


def test_gamification_read_leaves_streak_alone_and_seeds_daily_quests():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(email="game@example.com", full_name="Player", role="STUDENT")
    db.add(user)
    db.flush()
    now = datetime(2025, 4, 10, 12, tzinfo=timezone.utc)
    db.add(UserGamification(user_id=user.id, xp=0, streak_days=3,
                            last_practice_date=now.date() - timedelta(days=1)))
    db.commit()
    state = ensure_gamification(db, user.id, now)
    # Opening the app is not practice: the retired columns are left as they were.
    assert state.streak_days == 3
    assert state.last_practice_date == now.date() - timedelta(days=1)
    assert len(state.quests) == 3
    update_quests(state, {"xp": 20})
    assert all(quest["progress"] == (20 if quest["kind"] == "xp" else 0) for quest in state.quests)
    db.close()


def test_incorrect_answer_does_not_reduce_xp_and_a_failed_run_awards_none():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(email="mistake@example.com", full_name="Learner", role="STUDENT")
    path = LearningPath(title="Course", slug="ear-first-piano-foundations")
    module = CurriculumModule(title="Module", slug="module", path=path)
    unit = CurriculumUnit(title="Unit", slug="unit", module=module)
    lesson = CurriculumLesson(title="C drill", slug="c-drill", unit=unit, display_order=1)
    CurriculumExercise(title="Find C", lesson=lesson, content={"concept": {"note": "C4", "pitch_class": "C"}})
    db.add_all([user, path, module, unit, lesson])
    db.flush()
    db.add(UserGamification(user_id=user.id, xp=15, streak_days=1))
    db.commit()

    log_lesson_attempt("c-drill", LessonAttemptIn(step="find", played_note="D4"), db, user)
    assert db.query(CourseLessonAttempt).one().correct is False
    assert db.query(UserGamification).one().xp == 15
    complete = complete_course_lesson("c-drill", LessonCompleteIn(), db, user)
    assert complete["passed"] is False and complete["xp_awarded"] == 0
    assert db.query(UserGamification).one().xp == 15
    db.close()
