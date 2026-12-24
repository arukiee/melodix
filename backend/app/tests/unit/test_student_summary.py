import uuid
from datetime import date, datetime, time, timedelta, timezone

from app.api.course import LessonCompleteIn, complete_course_lesson, get_gamification, log_lesson_attempt, LessonAttemptIn
from app.api.student_progress import add_practice_time, get_stats, save_scored_session
from app.models.course_learning import CourseAttempt
from app.models.course_lesson import CourseLessonAttempt, CourseLessonRun
from app.models.curriculum import CurriculumLesson
from app.models.practice_day import PracticeDay
from app.models.practice_note_result import PracticeNoteResult
from app.models.practice_session import PracticeSession
from app.models.profile import Profile
from app.models.song import Song
from app.models.user_gamification import UserGamification
from app.schemas.progress import PracticeSessionCreate, PracticeTimeIn
from app.services import student_summary as summary
from app.services.gamification import ensure_gamification
from app.tests.unit.test_course_lesson import setup_course

UTC = timezone.utc


def _noon(days_ago: int) -> datetime:
    return datetime.combine(summary.local_today(0) - timedelta(days=days_ago), time(12), tzinfo=UTC)


def _lesson_attempt(db, user, when, correct=True, response_ms=None):
    lesson = db.query(CurriculumLesson).filter_by(slug="hear-c").one()
    db.add(CourseLessonAttempt(user_id=user.id, lesson_id=lesson.id, step="find", target_note="C4",
                               played_note="C4" if correct else "D4", correct=correct,
                               response_time_ms=response_ms, created_at=when))


def _session(db, user, when, xp=0):
    db.add(PracticeSession(user_id=user.id, song_id=uuid.uuid4(), phase=1, accuracy=90, xp_earned=xp, created_at=when))


def test_no_data_gives_zero_streak_and_no_percentages():
    db, user = setup_course()
    result = summary.student_summary(db, user.id, 0)
    assert result["streak"] == 0 and result["last_active"] is None and result["last_practice_date"] is None
    assert result["total_xp"] == 0 and (result["level"], result["level_title"]) == (1, "Beginner")
    assert result["accuracy"] == {"correct": 0, "answered": 0, "percent": None}
    assert result["average_response_ms"] is None and result["completed_lessons"] == 0


def test_single_day_and_gap_day():
    db, user = setup_course()
    _lesson_attempt(db, user, _noon(0))
    db.commit()
    assert summary.streak(db, user.id, 0) == 1
    _lesson_attempt(db, user, _noon(2))  # gap yesterday: the older day does not join the streak
    db.commit()
    assert summary.streak(db, user.id, 0) == 1
    _session(db, user, _noon(1))
    db.commit()
    assert summary.streak(db, user.id, 0) == 3


def test_course_only_student_has_a_streak_and_xp():
    db, user = setup_course()
    log_lesson_attempt("hear-c", LessonAttemptIn(step="find", played_note="C4"), db, user)
    completion = complete_course_lesson("hear-c", LessonCompleteIn(), db, user)
    result = summary.student_summary(db, user.id, 0)
    assert result["streak"] == 1 and result["completed_lessons"] == 1
    assert result["total_xp"] == completion["xp_awarded"] > 0
    assert db.query(PracticeSession).count() == 0  # course XP never lands in practice_sessions.xp_earned


def test_idle_clock_time_alone_never_makes_a_streak_day():
    db, user = setup_course()
    db.add(PracticeDay(user_id=user.id, local_date=summary.local_today(0), seconds=3600))
    db.commit()
    assert summary.streak(db, user.id, 0) == 0
    _lesson_attempt(db, user, _noon(0))
    db.commit()
    assert summary.streak(db, user.id, 0) == 1


def test_activity_either_side_of_utc_midnight_uses_the_students_local_day():
    db, user = setup_course()
    _lesson_attempt(db, user, datetime(2026, 12, 12, 23, 50, tzinfo=UTC))
    _lesson_attempt(db, user, datetime(2026, 12, 13, 0, 10, tzinfo=UTC))
    db.commit()
    assert summary.practice_dates(db, user.id, 0) == {date(2026, 12, 12), date(2026, 12, 13)}
    assert summary.practice_dates(db, user.id, -330) == {date(2026, 12, 13)}  # India: 05:20 and 05:40 on the 13th
    assert summary.practice_dates(db, user.id, 480) == {date(2026, 12, 12)}   # Los Angeles: 15:50 and 16:10 on the 12th


def test_teacher_view_uses_the_students_stored_offset_not_the_teachers():
    db, user = setup_course()
    _lesson_attempt(db, user, datetime(2026, 12, 13, 3, 0, tzinfo=UTC))  # 19:00 on the 12th for a student in LA
    db.commit()
    student_offset, teacher_offset = 480, -330
    offset = summary.resolve_offset(None, student_offset)  # teacher views pass no browser offset for the student
    assert offset == 480 != teacher_offset
    assert summary.practice_dates(db, user.id, offset) == {date(2026, 12, 12)}


def test_offset_resolution_prefers_browser_then_stored_then_utc_and_ignores_garbage():
    assert summary.resolve_offset(-330, 480) == -330
    assert summary.resolve_offset(None, 480) == 480
    assert summary.resolve_offset(None, None) == 0
    for garbage in (99999, -841, 7, True, "330", 330.0):
        assert summary.clean_offset(garbage) is None
        assert summary.resolve_offset(garbage, None) == 0
    assert summary.resolve_offset(99999, 480) == 480


def test_practice_clock_stores_a_valid_offset_and_ignores_garbage():
    db, user = setup_course()
    db.add(Profile(user_id=user.id))
    db.commit()
    db.refresh(user)
    add_practice_time(PracticeTimeIn(seconds=30, tz_offset_minutes=-330), db, user)
    assert user.profile.tz_offset_minutes == -330
    add_practice_time(PracticeTimeIn(seconds=30, tz_offset_minutes=99999), db, user)
    assert user.profile.tz_offset_minutes == -330  # kept; the seconds still counted on the stored local day
    assert sum(row.seconds for row in db.query(PracticeDay)) == 60


def test_opening_the_app_never_changes_the_streak():
    db, user = setup_course()
    for day in range(3):  # three consecutive app opens with no practice
        ensure_gamification(db, user.id, now=_noon(2 - day))
    db.commit()
    assert db.query(UserGamification).one().streak_days == 0
    first = get_gamification(db, user, None)
    second = get_gamification(db, user, None)
    assert first["streak_days"] == second["streak_days"] == 0
    assert first["last_practice_date"] is None


def test_total_xp_adds_course_xp_and_session_xp_once():
    db, user = setup_course()
    db.add(UserGamification(user_id=user.id, xp=25))
    db.commit()
    song = Song(title="Session XP")
    db.add(song)
    db.flush()
    session = save_scored_session(PracticeSessionCreate(song_id=song.id, phase=1, accuracy=92, pitch_score=100,
                                                   rhythm_score=88, bpm=90, target_bpm=90, duration_seconds=120), db, user, uuid.uuid4())
    assert db.query(UserGamification).one().xp == 25  # a song session never adds to user_stats.xp
    assert summary.total_xp(db, user.id) == 25 + session.xp_earned
    assert summary.level_for(199) == (1, "Beginner") and summary.level_for(200) == (2, "Novice")
    assert summary.level_for(9999) == (7, "Maestro")


def test_stats_and_gamification_report_the_same_streak_and_xp():
    db, user = setup_course()
    db.add(UserGamification(user_id=user.id, xp=40))
    _session(db, user, _noon(0), xp=60)
    _lesson_attempt(db, user, _noon(1))
    db.commit()
    stats = get_stats(0, db, user)
    game = get_gamification(db, user, 0)
    assert (stats.streak, stats.total_xp) == (game["streak_days"], game["xp"]) == (2, 100)


def test_accuracy_needs_twenty_answers_and_counts_timing_errors_as_wrong():
    db, user = setup_course()
    now = datetime.now(UTC)
    for index in range(10):
        _lesson_attempt(db, user, now - timedelta(minutes=index), correct=index < 8)
    for kind in ("correct", "correct", "correct", "early", "late", "missed", "wrong_pitch", "correct", "correct"):
        db.add(PracticeNoteResult(user_id=user.id, expected_pitch=60, result_type=kind, created_at=now))
    _lesson_attempt(db, user, now - timedelta(days=31))  # outside the 30-day window
    db.commit()
    assert summary.accuracy(db, user.id) == {"correct": 13, "answered": 19, "percent": None}

    db.add(PracticeNoteResult(user_id=user.id, expected_pitch=60, result_type="correct", created_at=now))
    db.commit()
    assert summary.accuracy(db, user.id) == {"correct": 14, "answered": 20, "percent": 70}


def test_a_course_answer_with_note_results_is_counted_per_note_not_twice():
    db, user = setup_course()
    lesson = db.query(CurriculumLesson).filter_by(slug="hear-c").one()
    exercise = lesson.exercises[0]
    played = CourseAttempt(user_id=user.id, lesson_id=lesson.id, exercise_id=exercise.id, item_key="C",
                           exercise_type="listen_and_play", input_source="on_screen", expected_answer="C",
                           is_correct=True)
    named = CourseAttempt(user_id=user.id, lesson_id=lesson.id, exercise_id=exercise.id, item_key="C",
                          exercise_type="listen_and_identify", input_source="on_screen", expected_answer="C",
                          is_correct=False)
    db.add_all([played, named])
    db.flush()
    db.add_all([PracticeNoteResult(user_id=user.id, course_attempt_id=played.id, expected_pitch=60, result_type=kind)
                for kind in ("correct", "late")])
    db.commit()
    assert summary.accuracy(db, user.id) == {"correct": 1, "answered": 3, "percent": None}
    skill = summary.skill_mastery(db, user.id, datetime.now(UTC))["C4"]
    assert (skill["answer_count"], skill["accuracy"]) == (2, 0.5)


def test_average_response_time_ignores_outliers_and_needs_ten_samples():
    db, user = setup_course()
    now = datetime.now(UTC)
    for ms in (1000,) * 9 + (45_000, 0, None):
        _lesson_attempt(db, user, now, response_ms=ms)
    db.commit()
    assert summary.average_response_ms(db, user.id) is None  # 9 usable samples
    _lesson_attempt(db, user, now, response_ms=3000)
    db.commit()
    assert summary.average_response_ms(db, user.id) == 1200
