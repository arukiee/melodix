from datetime import datetime, timedelta, timezone
from typing import List, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_student
from app.core.database import get_db
from app.models.course_learning import CourseAttempt, CourseConfusionPair, CourseLearnerItem
from app.models.practice_note_result import PracticeNoteResult
from app.models.curriculum import CurriculumExercise, CurriculumLesson, CurriculumSong, LearningPath
from app.models.course_lesson import CourseLessonAttempt, CourseLessonProgress, CourseLessonRun
from app.models.user_exercise_attempt import UserExerciseAttempt
from app.services.gamification import ensure_gamification, update_quests, stars_for_score
from app.models.user import User
from app.services.course_learning import baseline_ms_for_item, evaluate_course_attempt, record_attempt
from app.services.targeted_practice import generate_targeted_practice
from app.services.student_summary import resolve_offset, student_summary
from app.services.exercise_mastery import skill_key_for, accuracy_for
from app.core.mastery_config import PASS_SCORE, RUN_WINDOW_HOURS

router = APIRouter(prefix="/course", tags=["course"])


def _path_and_lessons(db: Session):
    path = db.query(LearningPath).filter_by(slug="section-one-foundations", is_published=True).first()
    if path is None:
        path = db.query(LearningPath).filter_by(slug="ear-first-piano-foundations", is_published=True).first()
    if path is None:
        raise HTTPException(status_code=404, detail="Course not found")
    lessons = [lesson for module in path.modules for unit in module.units for lesson in unit.lessons]
    return path, lessons


def _progress(db: Session, user_id, lesson: CurriculumLesson, initial_status="locked"):
    progress = db.query(CourseLessonProgress).filter_by(user_id=user_id, lesson_id=lesson.id).first()
    if progress is None:
        progress = CourseLessonProgress(user_id=user_id, lesson_id=lesson.id, status=initial_status)
        try:
            with db.begin_nested():
                db.add(progress)
                db.flush()
        except IntegrityError:
            progress = db.query(CourseLessonProgress).filter_by(user_id=user_id, lesson_id=lesson.id).one()
    return progress


def _available(db: Session, user_id, lessons: list[CurriculumLesson], lesson: CurriculumLesson):
    index = lessons.index(lesson)
    if index == 0:
        return True
    previous = _progress(db, user_id, lessons[index - 1])
    return previous.status == "completed"


@router.get("")
def get_course(db: Session = Depends(get_db), current_user: User = Depends(get_current_active_student)):
    path, lessons = _path_and_lessons(db)
    lesson_statuses = {}
    for index, lesson in enumerate(lessons):
        progress = _progress(db, current_user.id, lesson, "available" if index == 0 else "locked")
        if progress.status != "completed" and _available(db, current_user.id, lessons, lesson):
            progress.status = "available"
        lesson_statuses[str(lesson.id)] = {"status": progress.status, "stars": progress.stars}
    db.commit()
    from app.api.curriculum import LearningPathSchema
    result = LearningPathSchema.model_validate(path).model_dump(mode="json")
    for module in result["modules"]:
        for unit in module["units"]:
            for lesson in unit["lessons"]:
                lesson["status"] = lesson_statuses[lesson["id"]]["status"]
                lesson["stars"] = lesson_statuses[lesson["id"]]["stars"]
    return result


@router.get("/lessons/{lesson_id_or_slug}")
def get_course_lesson(
    lesson_id_or_slug: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    from uuid import UUID as UUIDType
    path, lessons = _path_and_lessons(db)
    lesson = next((item for item in lessons if item.slug == lesson_id_or_slug), None)
    if lesson is None:
        try:
            lesson = next((item for item in lessons if item.id == UUIDType(lesson_id_or_slug)), None)
        except ValueError:
            pass
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")
    progress = _progress(db, current_user.id, lesson, "available" if lessons[0].id == lesson.id else "locked")
    if progress.status != "completed" and _available(db, current_user.id, lessons, lesson):
        progress.status = "available"
    db.commit()
    if progress.status == "locked":
        raise HTTPException(status_code=403, detail="Lesson is locked")
    exercise = lesson.exercises[0] if lesson.exercises else None
    content = (exercise.content or {}) if exercise else {}
    concept = content.get("concept") or {}
    return {
        "id": str(lesson.id), "title": lesson.title, "slug": lesson.slug,
        "lesson_type": lesson.lesson_type,
        "learning_goal": lesson.learning_goal, "display_order": lesson.display_order,
        "status": progress.status, "target_note": concept.get("note"),
        "teaching_text": content.get("teaching_text", "Listen closely, then find the matching key."),
        "rounds": content.get("rounds", {"hear": 1, "find": 5, "name": 3}),
        "options": content.get("name_options", ["C", "D", "E", "F", "G"]),
        "exercise_id": str(exercise.id) if exercise else None,
        "exercises": [{"id": str(item.id), "order_index": item.display_order, "type": item.exercise_type,
                       "payload": (item.content or {}).get("concept", {})}
                      for item in lesson.exercises],
        "song": ({"id": str(lesson.song.id), "title": lesson.song.title, "bpm": lesson.song.bpm,
                  "time_signature": lesson.song.time_signature, "golden_midi": lesson.song.golden_midi}
                 if lesson.song else None),
        "stars": progress.stars,
    }


class LessonAttemptIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step: Literal["find", "name", "locate_note", "note_match", "rhythm_tap", "pitch_order", "create_note"]
    played_note: str = Field(min_length=1, max_length=120)
    exercise_id: Optional[UUID] = None
    tap_errors_ms: List[int] = Field(default_factory=list, max_length=32)
    response_time_ms: Optional[int] = Field(default=None, ge=0, le=600_000)


@router.post("/lessons/{lesson_id_or_slug}/attempts")
def log_lesson_attempt(
    lesson_id_or_slug: str,
    payload: LessonAttemptIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    from uuid import UUID as UUIDType
    _, lessons = _path_and_lessons(db)
    lesson = next((item for item in lessons if item.slug == lesson_id_or_slug), None)
    if lesson is None:
        try:
            lesson = next((item for item in lessons if item.id == UUIDType(lesson_id_or_slug)), None)
        except ValueError:
            pass
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")
    progress = _progress(db, current_user.id, lesson, "available" if lessons[0].id == lesson.id else "locked")
    if progress.status == "locked" and not _available(db, current_user.id, lessons, lesson):
        raise HTTPException(status_code=403, detail="Lesson is locked")
    if progress.status != "completed":
        progress.status = "available"
    exercise = next((item for item in lesson.exercises if payload.exercise_id and item.id == payload.exercise_id), None)
    exercise = exercise or (lesson.exercises[0] if lesson.exercises else None)
    concept = ((exercise.content or {}).get("concept") or {}) if exercise else {}
    played = payload.played_note.strip().upper()
    target = str(concept.get("target_note") or concept.get("note") or "rhythm")
    if payload.step in {"find", "name", "locate_note", "note_match", "create_note"}:
        midi = concept.get("target_midi")
        if midi is None:
            midi = _note_name_to_midi(target)
        played_midi = _note_name_to_midi(played)
        correct = played == target.rstrip("0123456789").upper() if payload.step in {"name", "note_match"} and played_midi is None else played_midi == midi
    elif payload.step == "pitch_order":
        expected = sorted(concept.get("notes", []))
        try:
            correct = [int(value) for value in played.split(",")] == expected
        except ValueError:
            correct = False
        target = "pitch"
    else:
        tolerance = int(concept.get("tolerance_ms", 100))
        correct = bool(payload.tap_errors_ms) and all(abs(error) <= tolerance for error in payload.tap_errors_ms)
        target = "rhythm"
    db.add(CourseLessonAttempt(
        user_id=current_user.id, lesson_id=lesson.id, step=payload.step,
        target_note=target[:8], played_note=played[:8], correct=correct,
        response_time_ms=payload.response_time_ms,
    ))
    db.commit()
    return {"correct": correct, "target_note": target}


def _note_name_to_midi(note: str) -> Optional[int]:
    import re
    pitch_classes = {"C": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3, "E": 4,
                     "F": 5, "F#": 6, "GB": 6, "G": 7, "G#": 8, "AB": 8, "A": 9, "A#": 10, "BB": 10, "B": 11}
    match = re.fullmatch(r"([A-G](?:#|B)?)(-?\d+)", note.upper())
    if not match or match.group(1) not in pitch_classes:
        return None
    return (int(match.group(2)) + 1) * 12 + pitch_classes[match.group(1)]


class LessonCompleteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    score: Optional[int] = Field(default=None, ge=0, le=1000)
    duration_seconds: Optional[int] = Field(default=None, ge=0, le=6 * 3600)


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _drill_run_score(db: Session, user_id, lesson: CurriculumLesson) -> int:
    """Score this run from the first answer to each exercise, or refuse a partial or expired run (409).

    Only lesson-run answers (POST /course/attempts from the lesson screen) may write
    user_exercise_attempts. Review and placement answers write course_lesson_attempts only,
    so they can never enter a run score.
    """
    now = datetime.now(timezone.utc)
    last_run = db.query(CourseLessonRun.created_at).filter_by(user_id=user_id, lesson_id=lesson.id).order_by(
        CourseLessonRun.created_at.desc()).first()
    run_start = _utc(last_run[0]) if last_run else None
    since = max(filter(None, [run_start, now - timedelta(hours=RUN_WINDOW_HOURS)]))
    exercise_ids = [exercise.id for exercise in lesson.exercises]
    rows = db.query(UserExerciseAttempt).filter(
        UserExerciseAttempt.user_id == user_id, UserExerciseAttempt.exercise_id.in_(exercise_ids),
        *([UserExerciseAttempt.attempted_at > run_start] if run_start else []),
    ).order_by(UserExerciseAttempt.attempted_at).all()
    first: dict = {}
    for row in rows:
        if _utc(row.attempted_at) >= since:
            first.setdefault(row.exercise_id, row.correct)
    if not exercise_ids or len(first) < len(exercise_ids):
        answered_before = {row.exercise_id for row in rows}
        expired = len(answered_before) == len(exercise_ids) and bool(exercise_ids)
        raise HTTPException(status_code=409, detail={
            "code": "run_expired" if expired else "run_incomplete",
            "message": "This run timed out, start again" if expired else "Answer every exercise first",
        })
    return round(sum(bool(value) for value in first.values()) / len(exercise_ids) * 1000)


@router.post("/lessons/{lesson_id_or_slug}/complete")
def complete_course_lesson(
    lesson_id_or_slug: str,
    payload: LessonCompleteIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    from uuid import UUID as UUIDType
    path, lessons = _path_and_lessons(db)
    lesson = next((item for item in lessons if item.slug == lesson_id_or_slug), None)
    if lesson is None:
        try:
            lesson = next((item for item in lessons if item.id == UUIDType(lesson_id_or_slug)), None)
        except ValueError:
            pass
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")
    progress = _progress(db, current_user.id, lesson, "available" if lessons[0].id == lesson.id else "locked")
    if progress.status == "locked" and not _available(db, current_user.id, lessons, lesson):
        raise HTTPException(status_code=403, detail="Lesson is locked")
    state = ensure_gamification(db, current_user.id)
    is_song = lesson.lesson_type == "song" or lesson.song is not None
    if is_song:
        if payload.score is None:
            raise HTTPException(status_code=409, detail="Submit the song score before saving lesson progress.")
        score = payload.score  # shortcut: song note scoring runs in the browser (SheetMusic is frozen); range checked 0-1000.
    elif path.slug == "section-one-foundations":
        score = _drill_run_score(db, current_user.id, lesson)  # any browser score is ignored
    else:
        # Fallback ear path (CourseLesson screen): unchanged scoring; its review and run answers share find/name.
        attempts = db.query(CourseLessonAttempt).filter_by(user_id=current_user.id, lesson_id=lesson.id).all()
        if len(attempts) < max(1, len(lesson.exercises)):
            raise HTTPException(status_code=409, detail="Complete each drill before saving lesson progress.")
        score = round(sum(attempt.correct for attempt in attempts) / len(attempts) * 1000)
    stars = stars_for_score(score)
    passed = score >= PASS_SCORE
    was_completed = progress.status == "completed"
    previous_stars = progress.stars
    # "completed" means passed; rows completed before the pass rule keep it, so nothing relocks.
    if passed:
        progress.status = "completed"
        progress.completed_at = datetime.now(timezone.utc)
    elif not was_completed:
        progress.status = "available"
    first_pass = passed and not was_completed
    progress.attempts += 1
    progress.best_score = max(progress.best_score or 0, score)
    progress.stars = max(progress.stars, stars)
    db.add(CourseLessonRun(user_id=current_user.id, lesson_id=lesson.id, score=score, stars=stars,
                           duration_seconds=payload.duration_seconds))
    xp_awarded = (20 if is_song else 10) * first_pass + max(0, progress.stars - previous_stars) * 5
    state.xp += xp_awarded
    # Every finished run, failed ones included, counts toward the day's drill or song quest; "lesson" counts first passes.
    update_quests(state, {"xp": xp_awarded, "song": int(is_song), "drill": int(not is_song),
                          "lesson": int(first_pass), "stars": max(0, progress.stars - previous_stars) if is_song else 0})
    db.commit()
    next_lesson = lessons[lessons.index(lesson) + 1] if lessons.index(lesson) + 1 < len(lessons) else None
    return {"status": progress.status, "score": score, "stars": stars, "best_stars": progress.stars,
            "passed": passed, "pass_score": PASS_SCORE, "xp_awarded": xp_awarded,
            "best_score": progress.best_score, "next_lesson_slug": next_lesson.slug if next_lesson else None,
            "next_unlocked": bool(next_lesson) and progress.status == "completed"}


@router.get("/gamification")
def get_gamification(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
    tz_offset_minutes: Optional[int] = Query(None),
):
    state = ensure_gamification(db, current_user.id)  # creates the row and rolls daily quests; never touches the streak
    db.commit()
    profile = current_user.profile
    summary = student_summary(db, current_user.id, resolve_offset(tz_offset_minutes, profile.tz_offset_minutes if profile else None))
    return {"xp": summary["total_xp"], "streak_days": summary["streak"],
            "last_practice_date": summary["last_practice_date"], "quests": state.quests or []}


class CourseAttemptIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    exercise_id: UUID
    answer_given: Optional[str] = Field(default=None, max_length=120)
    notes_played: List[dict] = []
    input_source: str = Field(pattern="^(on_screen|midi|microphone)$")
    response_time_ms: Optional[int] = Field(default=None, ge=0)
    hints_used: int = Field(default=0, ge=0)
    replays_used: int = Field(default=0, ge=0)
    tap_errors_ms: List[int] = Field(default_factory=list, max_length=32)


class CourseNoteResultIn(BaseModel):
    expected_pitch: int
    played_pitch: Optional[int] = None
    result_type: str = Field(pattern="^(correct|wrong_pitch|early|late|missed)$")
    timing_offset_ms: Optional[int] = None


@router.post("/attempts/{attempt_id}/note-results", status_code=201)
def save_course_note_results(
    attempt_id: UUID,
    results: List[CourseNoteResultIn],
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    attempt = db.query(CourseAttempt).filter(
        CourseAttempt.id == attempt_id,
        CourseAttempt.user_id == current_user.id,
    ).first()
    if attempt is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Course attempt not found")
    db.add_all([
        PracticeNoteResult(
            course_attempt_id=attempt.id,
            user_id=current_user.id,
            exercise_id=attempt.exercise_id,
            expected_pitch=result.expected_pitch,
            played_pitch=result.played_pitch,
            result_type=result.result_type,
            timing_offset_ms=result.timing_offset_ms,
        )
        for result in results
    ])
    db.commit()
    return {"saved": len(results)}


@router.post("/attempts")
def submit_course_attempt(
    payload: CourseAttemptIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    exercise = db.query(CurriculumExercise).filter(CurriculumExercise.id == payload.exercise_id).first()
    if exercise is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Exercise not found")
    concept = (exercise.content or {}).get("concept") or {}
    exercise_type = exercise.exercise_type.lower()
    if exercise_type in {"locate_note", "note_match", "create_note", "ear_identify", "rhythm_tap", "pitch_order"}:
        _, lessons = _path_and_lessons(db)
        lesson = exercise.lesson
        progress = _progress(db, current_user.id, lesson, "available" if lessons and lessons[0].id == lesson.id else "locked")
        if progress.status == "locked" and not _available(db, current_user.id, lessons, lesson):
            raise HTTPException(status_code=403, detail="Lesson is locked")
        if exercise_type == "ear_identify":
            expected = str(concept.get("correct_note", ""))
            correct = bool(expected) and (payload.answer_given or "").strip().upper() == expected.upper()
        elif exercise_type == "rhythm_tap":
            tolerance = int(concept.get("tolerance_ms", 100))
            correct = bool(payload.tap_errors_ms) and all(abs(error) <= tolerance for error in payload.tap_errors_ms)
        elif exercise_type == "pitch_order":
            expected = sorted(int(value) for value in concept.get("notes", []))
            try:
                correct = [int(value) for value in (payload.answer_given or "").split(",")] == expected
            except ValueError:
                correct = False
        else:
            expected = str(concept.get("target_note") or concept.get("target_midi") or "")
            correct = (payload.answer_given or "").strip().upper() == expected.upper()
        row = UserExerciseAttempt(user_id=current_user.id, exercise_id=exercise.id,
                                  skill_key=skill_key_for(exercise_type, concept), correct=correct)
        db.add(row)
        target = str(concept.get("correct_note") or concept.get("target_note") or concept.get("target_midi") or "rhythm")
        db.add(CourseLessonAttempt(user_id=current_user.id, lesson_id=lesson.id, step=exercise_type,
                                   target_note=target[:8], played_note=(payload.answer_given or "")[:8], correct=correct,
                                   response_time_ms=payload.response_time_ms))
        db.commit()
        return {"id": str(row.id), "is_correct": correct, "skill_key": row.skill_key}
    expected_note = str(concept.get("note") or "")
    expected_identity = str(concept.get("pitch_class") or expected_note)
    if not expected_note:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail="Exercise has no expected answer")
    stages = concept.get("stages") or (exercise.content or {}).get("stages") or []
    exercise_type = "listen_and_identify" if payload.answer_given is not None else "listen_and_play"
    expected_notes = concept.get("notes") or []
    baseline = baseline_ms_for_item(
        db, user_id=current_user.id, item_key=expected_identity, exercise_type=exercise.exercise_type
    )
    evaluated = evaluate_course_attempt(
        exercise_type=exercise_type,
        expected_identity=expected_identity,
        expected_note=expected_note,
        answer_given=payload.answer_given,
        notes_played=payload.notes_played,
        response_time_ms=payload.response_time_ms,
        baseline_ms=baseline,
        hints_used=payload.hints_used,
        expected_notes=expected_notes,
        expected_quality=concept.get("quality"),
        expected_inversion=concept.get("inversion"),
    )
    attempt = record_attempt(
        db,
        user_id=current_user.id,
        lesson_id=exercise.lesson_id,
        exercise_id=payload.exercise_id,
        item_key=expected_identity,
        category=str(concept.get("kind") or "note"),
        exercise_type=exercise.exercise_type,
        input_source=payload.input_source,
        expected_answer=expected_identity,
        given_answer=payload.answer_given,
        actual_notes=payload.notes_played,
        response_time_ms=payload.response_time_ms,
        hints_used=payload.hints_used,
        replays_used=payload.replays_used,
        evaluated=evaluated,
    )
    db.add(UserExerciseAttempt(user_id=current_user.id, exercise_id=exercise.id,
                               skill_key=skill_key_for(exercise_type, concept), correct=attempt.is_correct))
    db.commit()
    return {
        "id": str(attempt.id),
        "is_correct": attempt.is_correct,
        "error_type": attempt.error_type,
    }


@router.get("/recommended-review")
def recommended_review(db: Session = Depends(get_db), current_user: User = Depends(get_current_active_student)):
    attempts = db.query(UserExerciseAttempt).filter_by(user_id=current_user.id).order_by(
        UserExerciseAttempt.attempted_at.desc()
    ).all()
    by_skill = {}
    for attempt in attempts:
        bucket = by_skill.setdefault(attempt.skill_key, [])
        if len(bucket) < 20:
            bucket.append(attempt)
    reviews = []
    for skill_key, recent in by_skill.items():
        accuracy = accuracy_for(recent)
        if accuracy >= 0.7:
            continue
        exercise = db.query(CurriculumExercise).filter_by(id=recent[0].exercise_id).first()
        lesson = exercise.lesson if exercise else None
        unit = lesson.unit if lesson else None
        if unit:
            reviews.append({"skill_key": skill_key, "accuracy": accuracy, "attempt_count": len(recent),
                            "unit_slug": unit.slug, "unit_title": unit.title})
    return sorted(reviews, key=lambda item: item["accuracy"])


@router.get("/mistakes")
def list_course_mistakes(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    items = db.query(CourseLearnerItem).filter(
        CourseLearnerItem.user_id == current_user.id,
    ).order_by(CourseLearnerItem.mastery.asc(), CourseLearnerItem.due_at.asc()).limit(50).all()
    confusions = db.query(CourseConfusionPair).filter(
        CourseConfusionPair.user_id == current_user.id,
    ).order_by(CourseConfusionPair.count.desc()).limit(20).all()
    attempts = db.query(CourseAttempt).filter(
        CourseAttempt.user_id == current_user.id,
    ).all()
    category_totals: dict[str, list[int]] = {}
    for attempt in attempts:
        category = (
            "hearing" if attempt.error_type == "identified_wrong"
            else "finding" if attempt.error_type == "played_wrong_key"
            else "speed" if attempt.error_type == "slow_correct"
            else None
        )
        if category:
            values = category_totals.setdefault(category, [0, 0])
            values[0] += 1
            values[1] += int(attempt.is_correct)
    return {
        "weak_items": [
            {"item_key": item.item_key, "category": item.category, "mastery": item.mastery, "due_at": item.due_at}
            for item in items
        ],
        "confusion_pairs": [
            {"expected": pair.expected_item, "answered": pair.answered_item, "count": pair.count}
            for pair in confusions
        ],
        "breakdown": {
            category: {"count": values[0], "correct": values[1]}
            for category, values in category_totals.items()
        },
        "progress": {
            "before": round(sum(item.mastery for item in items) / len(items), 2) if items else 0,
            "after": round(sum(item.mastery for item in items) / len(items), 2) if items else 0,
        },
    }


@router.get("/targeted-practice")
def targeted_practice(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    return {"items": generate_targeted_practice(db, user_id=current_user.id)}
