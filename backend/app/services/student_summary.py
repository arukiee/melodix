"""One definition of streak, XP, level and accuracy, shared by student and teacher views.

Offsets follow JS getTimezoneOffset(): minutes of UTC minus local (India is -330).
"""

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.mastery_config import (
    MASTERY_HALF_LIFE_DAYS, SKILL_ANSWER_WINDOW, SKILL_MASTERED_MIN_ANSWERS,
    SKILL_MASTERED_STRENGTH, SKILL_MIN_ANSWERS, SKILL_REVIEW_BELOW,
    STATUS_ACTIVE_MAX_DAYS, STATUS_SLOWING_MAX_DAYS, STRUGGLING_ACCURACY_BELOW,
)
from app.models.course_learning import CourseAttempt
from app.models.course_lesson import CourseLessonAttempt, CourseLessonProgress, CourseLessonRun
from app.models.curriculum import CurriculumLesson
from app.models.practice_day import PracticeDay
from app.models.practice_note_result import PracticeNoteResult
from app.models.practice_session import PracticeSession
from app.models.user_gamification import UserGamification
from app.services import practice_time
from app.services.exercise_mastery import note_name_to_midi, pitch_name

ACCURACY_WINDOW_DAYS = 30
MIN_ACCURACY_ANSWERS = 20
MAX_RESPONSE_MS = 30_000
MIN_RESPONSE_SAMPLES = 10
LEVEL_THRESHOLDS = [0, 200, 500, 1000, 2000, 3500, 5000]
LEVEL_TITLES = ["Beginner", "Novice", "Learner", "Intermediate", "Advanced", "Expert", "Maestro"]


def clean_offset(value) -> Optional[int]:
    """A usable UTC offset, or None: an integer within -14h..+14h on a 15-minute step (every real zone is)."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if -840 <= value <= 840 and value % 15 == 0 else None


def resolve_offset(request_offset=None, stored_offset=None) -> int:
    """Browser offset from the request first, then the profile's last-seen offset, then UTC."""
    for value in (request_offset, stored_offset):
        if clean_offset(value) is not None:
            return value
    return 0


def local_today(tz_offset_minutes: int) -> date:
    return (datetime.now(timezone.utc) - timedelta(minutes=tz_offset_minutes)).date()


def local_date(value: datetime, tz_offset_minutes: int) -> date:
    # shortcut: applies today's offset to past rows, so a DST change or a trip can shift an old activity by a day; store the IANA zone if that matters.
    value = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return (value - timedelta(minutes=tz_offset_minutes)).date()


def streak_from_dates(days: set, today: date) -> int:
    """Consecutive local days with practice, ending today or yesterday."""
    day = today if today in days else today - timedelta(days=1)
    streak = 0
    while day in days:
        streak += 1
        day -= timedelta(days=1)
    return streak


def _activity_times(db: Session, user_id) -> Iterable[datetime]:
    # Only recorded practice counts: song sessions, answered course questions and finished lessons.
    # practice_days (the time-on-page clock) is deliberately not a source, so idle app time never makes a day.
    for column, user_column in (
        (PracticeSession.created_at, PracticeSession.user_id),
        (CourseLessonAttempt.created_at, CourseLessonAttempt.user_id),
        (CourseAttempt.created_at, CourseAttempt.user_id),
        (CourseLessonRun.created_at, CourseLessonRun.user_id),
    ):
        for (created,) in db.query(column).filter(user_column == user_id, column.isnot(None)):
            yield created


def practice_dates(db: Session, user_id, tz_offset_minutes: int) -> set:
    return {local_date(created, tz_offset_minutes) for created in _activity_times(db, user_id)}


def streak(db: Session, user_id, tz_offset_minutes: int) -> int:
    return streak_from_dates(practice_dates(db, user_id, tz_offset_minutes), local_today(tz_offset_minutes))


def total_xp(db: Session, user_id) -> int:
    """Course and quest XP (user_stats.xp) plus song-session XP; the two are written by different endpoints."""
    course_xp = db.query(UserGamification.xp).filter(UserGamification.user_id == user_id).scalar() or 0
    session_xp = db.query(func.coalesce(func.sum(PracticeSession.xp_earned), 0)).filter(
        PracticeSession.user_id == user_id).scalar()
    return int(course_xp) + int(session_xp)


def level_for(xp: int) -> tuple[int, str]:
    level = max(1, sum(1 for threshold in LEVEL_THRESHOLDS if xp >= threshold))
    return level, LEVEL_TITLES[level - 1]


def accuracy(db: Session, user_id, now: Optional[datetime] = None) -> dict:
    """Correct answers out of all answers in the last 30 days; percent is None below 20 answers.

    One answer is: a course lesson question (course_lesson_attempts), a course exercise answer
    (course_attempts) that has no per-note results, or one expected note (practice_note_results,
    from songs or course exercises). Only result_type 'correct' is right; wrong_pitch, early, late
    and missed are answered and wrong. Extra notes are not stored, so they never count.
    """
    since = (now or datetime.now(timezone.utc)) - timedelta(days=ACCURACY_WINDOW_DAYS)
    answered = correct = 0
    for (ok,) in db.query(CourseLessonAttempt.correct).filter(
            CourseLessonAttempt.user_id == user_id, CourseLessonAttempt.created_at >= since):
        answered, correct = answered + 1, correct + int(bool(ok))
    noted = db.query(PracticeNoteResult.course_attempt_id).filter(PracticeNoteResult.course_attempt_id.isnot(None))
    for (ok,) in db.query(CourseAttempt.is_correct).filter(
            CourseAttempt.user_id == user_id, CourseAttempt.created_at >= since, CourseAttempt.id.notin_(noted)):
        answered, correct = answered + 1, correct + int(bool(ok))
    for (kind,) in db.query(PracticeNoteResult.result_type).filter(
            PracticeNoteResult.user_id == user_id, PracticeNoteResult.created_at >= since):
        answered, correct = answered + 1, correct + int(kind == "correct")
    percent = round(100 * correct / answered) if answered >= MIN_ACCURACY_ANSWERS else None
    return {"correct": correct, "answered": answered, "percent": percent}


def average_response_ms(db: Session, user_id, now: Optional[datetime] = None) -> Optional[int]:
    """Mean response time of course answers in the last 30 days, from 1 ms to 30 s; None below 10 such answers."""
    since = (now or datetime.now(timezone.utc)) - timedelta(days=ACCURACY_WINDOW_DAYS)
    values = []
    for model in (CourseLessonAttempt, CourseAttempt):
        values += [ms for (ms,) in db.query(model.response_time_ms).filter(
            model.user_id == user_id, model.created_at >= since,
            model.response_time_ms > 0, model.response_time_ms <= MAX_RESPONSE_MS)]
    return round(sum(values) / len(values)) if len(values) >= MIN_RESPONSE_SAMPLES else None


def status_for(days_since_active: Optional[int]) -> str:
    if days_since_active is None:
        return "Not started"
    if days_since_active <= STATUS_ACTIVE_MAX_DAYS:
        return "Active"
    return "Slowing down" if days_since_active <= STATUS_SLOWING_MAX_DAYS else "Inactive"


def student_summary(db: Session, user_id, tz_offset_minutes: int, now: Optional[datetime] = None) -> dict:
    days = practice_dates(db, user_id, tz_offset_minutes)
    today = local_today(tz_offset_minutes)
    times = list(_activity_times(db, user_id))
    xp = total_xp(db, user_id)
    level, title = level_for(xp)
    last_active = max((t if t.tzinfo else t.replace(tzinfo=timezone.utc) for t in times), default=None)
    days_since = None if last_active is None else (today - local_date(last_active, tz_offset_minutes)).days
    week_seconds = db.query(func.coalesce(func.sum(PracticeDay.seconds), 0)).filter(
        PracticeDay.user_id == user_id, PracticeDay.local_date > today - timedelta(days=7),
        PracticeDay.local_date <= today).scalar()
    result_accuracy = accuracy(db, user_id, now)
    return {
        "last_active": last_active,
        "days_since_active": days_since,
        "status": status_for(days_since),
        "struggling": result_accuracy["percent"] is not None and result_accuracy["percent"] < STRUGGLING_ACCURACY_BELOW,
        "practice_minutes_7d": int(week_seconds) // 60,
        "last_practice_date": max(days, default=None),
        "streak": streak_from_dates(days, today),
        "practice_minutes_today": practice_time.seconds_on(db, user_id, today) // 60,
        "total_practice_minutes": practice_time.total_seconds(db, user_id) // 60,
        "completed_lessons": db.query(func.count(CourseLessonProgress.id)).filter(
            CourseLessonProgress.user_id == user_id, CourseLessonProgress.completed_at.isnot(None)).scalar(),
        "placed_lessons": db.query(func.count(CourseLessonProgress.id)).filter(
            CourseLessonProgress.user_id == user_id, CourseLessonProgress.placed_at.isnot(None),
            CourseLessonProgress.completed_at.is_(None)).scalar(),
        "total_xp": xp,
        "level": level,
        "level_title": title,
        "accuracy": result_accuracy,
        "average_response_ms": average_response_ms(db, user_id, now),
    }


RHYTHM_SKILLS = {
    "s1-u3-drills": "Unit 3 rhythm: quarter notes",
    "s1-u4-drills": "Unit 4 rhythm: half notes",
    "s1-u8-drills": "Unit 8 rhythm: eighth notes",
    "s1-u9-drills": "Unit 9 rhythm: rests",
}


def skill_mastery(db: Session, user_id, now: datetime) -> dict:
    """Compute mastery for observed notes and rhythm drills from their most recent answers."""
    answers = defaultdict(list)
    for attempt, lesson_slug in db.query(CourseLessonAttempt, CurriculumLesson.slug).outerjoin(
        CurriculumLesson, CurriculumLesson.id == CourseLessonAttempt.lesson_id
    ).filter(CourseLessonAttempt.user_id == user_id).order_by(CourseLessonAttempt.id):
        if attempt.target_note == "rhythm" and attempt.step in {"rhythm_tap", "placement", "review", "review_complete"}:
            key = lesson_slug if lesson_slug in RHYTHM_SKILLS else None
        elif attempt.step == "pitch_order":
            key = None
        else:
            key = pitch_name(note_name_to_midi(attempt.target_note))
        if key:
            answers[key].append((attempt.created_at, bool(attempt.correct)))

    for row in db.query(PracticeNoteResult).filter_by(user_id=user_id).order_by(PracticeNoteResult.id):
        key = pitch_name(row.expected_pitch)
        if key and row.created_at is not None:
            answers[key].append((row.created_at, row.result_type == "correct"))

    return {key: {"label": RHYTHM_SKILLS.get(key, key), **skill_strength(rows, now)} for key, rows in answers.items()}


def skill_strength(rows, now: datetime) -> dict:
    """The one definition of weak: decayed accuracy of a key's last answers, from (time, correct) pairs."""
    now = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    recent = sorted(
        ((t if t.tzinfo else t.replace(tzinfo=timezone.utc), correct) for t, correct in rows),
        key=lambda answer: answer[0], reverse=True,
    )[:SKILL_ANSWER_WINDOW]
    count = len(recent)
    last_answered = recent[0][0]
    days_idle = max(0, (now - last_answered) / timedelta(days=1))
    accuracy = sum(correct for _, correct in recent) / count
    strength = accuracy * 0.5 ** (days_idle / MASTERY_HALF_LIFE_DAYS)
    review_due = count >= SKILL_MIN_ANSWERS and strength < SKILL_REVIEW_BELOW
    if count < SKILL_MIN_ANSWERS:
        level = "not enough data"
    elif review_due:
        level = "Learning"
    elif count >= SKILL_MASTERED_MIN_ANSWERS and strength >= SKILL_MASTERED_STRENGTH:
        level = "Mastered"
    else:
        level = "Practising"
    return {"strength": strength, "accuracy": accuracy, "level": level, "answer_count": count,
            "last_answered": last_answered, "review_due": review_due}


def weak_notes(skills: dict) -> list[str]:
    return sorted(
        (key for key, skill in skills.items() if skill["review_due"] and key not in RHYTHM_SKILLS),
        key=lambda key: (skills[key]["strength"], key),
    )
