from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import List, Literal, Optional
from uuid import UUID, uuid4, uuid5

from fastapi import APIRouter, Depends, HTTPException, Query
from jose import JWTError, jwt
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_student
from app.core.database import get_db
from app.core.config import settings
from app.db.course_pilot import PILOT_HREF, PILOT_ID, PILOT_SLUG, pilot_path
from app.models.course_learning import CourseAttempt, CourseConfusionPair, CourseLearnerItem
from app.models.practice_note_result import PracticeNoteResult
from app.models.practice_session import PracticeSession
from app.models.curriculum import CurriculumExercise, CurriculumLesson, CurriculumSong, LearningPath
from app.services.course_song import StartSong, Performance, score_performance, song_version
from app.models.course_lesson import CourseSongTake, CourseLessonAttempt, CourseLessonProgress, CourseLessonRun
from app.models.user_exercise_attempt import UserExerciseAttempt
from app.services.gamification import ensure_gamification, update_quests, stars_for_score, STAR_SCORES
from app.models.user import User
from app.services.course_learning import baseline_ms_for_item, evaluate_course_attempt, record_attempt
from app.services.targeted_practice import generate_targeted_practice
from app.services.student_summary import RHYTHM_SKILLS, local_date, resolve_offset, skill_mastery, student_summary
from app.services.exercise_mastery import note_name_to_midi, pitch_name, skill_key_for
from app.core.mastery_config import PASS_SCORE, RUN_WINDOW_HOURS

REVIEW_FOCUS = 3

router = APIRouter(prefix="/course", tags=["course"])
PLACEMENT_UNIT_LIMIT = 8


@dataclass(frozen=True)
class CoursePath:
    student_id: UUID
    version: Literal["legacy", "ear-first", "pilot-v1"]
    path: LearningPath
    lessons: list[CurriculumLesson]

    def placement_open(self, db: Session) -> bool:
        if self.version == "pilot-v1":
            return False
        # Only a real pass beyond Unit 1 closes the legacy offer.
        unit_one = [lesson.id for lesson in self.lessons if lesson.slug.startswith("s1-u1-")]
        return db.query(CourseLessonProgress.id).filter(
            CourseLessonProgress.user_id == self.student_id, CourseLessonProgress.completed_at.isnot(None),
            CourseLessonProgress.lesson_id.notin_(unit_one)).first() is None


def select_course_path(db: Session, student_id: UUID) -> CoursePath:
    """Select for the learner, including on teacher requests."""
    if student_id in settings.COURSE_PILOT_STUDENT_IDS:
        path = pilot_path()
        return CoursePath(student_id, "pilot-v1", path, path.modules[0].units[0].lessons)
    for version, slug in (("legacy", "section-one-foundations"), ("ear-first", "ear-first-piano-foundations")):
        path = db.query(LearningPath).filter_by(slug=slug, is_published=True).first()
        if path is not None:
            lessons = [lesson for module in path.modules for unit in module.units for lesson in unit.lessons]
            return CoursePath(student_id, version, path, lessons)
    raise HTTPException(status_code=404, detail="Course not found")


def _require_playable(student_id: UUID, lesson: str | None = None):
    # Old tabs and signed review/placement plans can outlive a change in preview access.
    if student_id in settings.COURSE_PILOT_STUDENT_IDS:
        raise HTTPException(status_code=403, detail="Unit 1 is a read-only preview. Return to Course to view it.")
    if lesson in (PILOT_SLUG, str(PILOT_ID)):
        raise HTTPException(status_code=404, detail="Lesson not found")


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
    previous = db.query(CourseLessonProgress).filter_by(user_id=user_id, lesson_id=lessons[index - 1].id).first()
    return bool(previous and (previous.status == "completed" or previous.completed_at
                              or (previous.best_score or 0) >= PASS_SCORE))


def _lesson_label(lesson):
    if lesson.unit.slug.startswith("section-one-unit-"):
        kind = "song" if lesson.lesson_type == "song" else "drills"
        return f"Unit {lesson.unit.display_order} {kind}"
    return lesson.title


def _lesson_path_state(lessons, progress, skills):
    states = {}
    frontier = None
    previous = None
    previous_lesson = None
    for lesson in lessons:
        row = progress.get(lesson.id)
        placed = bool(row and row.placed_at is not None and row.completed_at is None)
        passed = placed or bool(row and ((row.best_score or 0) >= PASS_SCORE))
        completed = bool(row and (passed or row.status == "completed" or row.completed_at))
        unlocked = completed or previous is None or previous["completed"] or bool(row and row.status == "available")
        current = unlocked and not completed and frontier is None
        if current:
            frontier = lesson
        exercise = lesson.exercises[0] if lesson.exercises and lesson.lesson_type != "song" else None
        concept = (exercise.content or {}).get("concept", {}) if exercise else {}
        target = concept.get("target_note") or concept.get("note")
        key = lesson.slug if lesson.slug in RHYTHM_SKILLS else target
        skill = skills.get(key, {})
        opened = bool(row and (row.completed_at or row.attempts))
        states[str(lesson.id)] = previous = {
            "status": "completed" if completed else "available" if unlocked else "locked",
            "state": "passed" if passed else "completed" if completed else "current" if current else "available" if unlocked else "locked",
            "completed": completed,
            "stars": row.stars if row and not placed else 0,
            "placed": placed,
            "review_due": passed and opened and skill.get("review_due", False),
            "skill_level": skill.get("level"),
            "locked_by": _lesson_label(previous_lesson) if not unlocked and previous_lesson else None,
        }
        previous_lesson = lesson
    return states, frontier


def _continue_target(first, frontier, reviews, new_learner, reviewed_today):
    if new_learner and first:
        return {"href": f"/course/lessons/{first.slug}", "label": f"Start {first.unit.title}"}
    if not reviewed_today and (len(reviews) >= 3 or (frontier is None and reviews)):
        return {"href": "/course/review", "label": f"Review {len(reviews)} weak skill{'s' if len(reviews) != 1 else ''}"}
    if frontier:
        label = frontier.title if frontier.lesson_type == "song" else f"Continue: {_lesson_label(frontier)}"
        return {"href": f"/course/lessons/{frontier.slug}", "label": label}
    return {"href": "/library", "label": "Section 1 complete"}


def _has_lesson_runs(db, user_id):
    return db.query(CourseLessonRun.id).filter_by(user_id=user_id).first() is not None


def _new_course_learner(db, user_id, progress, skills):
    return not skills and not any(
        row.status == "completed" or row.completed_at or row.placed_at or (row.best_score or 0) >= PASS_SCORE
        for row in progress
    ) and not any(db.query(model.id).filter_by(user_id=user_id).first() for model in (
        CourseLessonAttempt, UserExerciseAttempt, CourseAttempt, CourseLessonRun, PracticeSession, PracticeNoteResult,
    ))


def _latest_placement_answer(db, user_id):
    return db.query(CourseLessonAttempt).filter_by(user_id=user_id, step="placement").order_by(
        CourseLessonAttempt.created_at.desc(), CourseLessonAttempt.id.desc()).first()


SUGGESTED_SONG_TITLES = ("Jingle Bells", "Mary Had a Little Lamb", "Ode to Joy", "Twinkle Twinkle Little Star")


def _song_suggestions(db, lessons, progress: dict) -> list:
    """After the Unit 7 song, suggest catalog songs, marking which use only notes the learner has passed."""
    from app.models.song import Song
    from app.models.transcription import Transcription
    from app.models.transcription_note import TranscriptionNote
    done = {lesson.slug for lesson in lessons if (row := progress.get(lesson.id)) and row.status == "completed"}
    if "s1-u7-song" not in done:
        return []
    learned = {pitch_name((exercise.content or {}).get("concept", {}).get("target_midi"))
               for lesson in lessons if lesson.slug in done for exercise in lesson.exercises} - {None}
    suggestions = []
    for title in SUGGESTED_SONG_TITLES:
        song = db.query(Song).filter(Song.title == title, Song.is_public.is_(True), Song.deleted_at.is_(None)).first()
        transcription = song and db.query(Transcription).filter_by(song_id=song.id).order_by(Transcription.created_at.desc()).first()
        if not transcription:
            continue
        notes = sorted({name for name, in db.query(TranscriptionNote.note_name).filter_by(transcription_id=transcription.id)},
                       key=note_name_to_midi)
        missing = [note for note in notes if note not in learned]
        suggestions.append({"song_id": str(song.id), "title": song.title, "difficulty": song.difficulty,
                            "notes": notes, "missing_notes": missing, "ready": not missing})
    return sorted(suggestions, key=lambda item: not item["ready"])


@router.get("")
def get_course(db: Session = Depends(get_db), current_user: User = Depends(get_current_active_student),
               tz_offset_minutes: Optional[int] = None):
    from app.api.curriculum import LearningPathSchema
    course = select_course_path(db, current_user.id)
    lessons = course.lessons
    result = LearningPathSchema.model_validate(course.path).model_dump(mode="json")
    if course.version == "pilot-v1":
        unit = result["modules"][0]["units"][0]
        unit["passed_count"] = 0
        unit["lessons"][0].update(_lesson_path_state(lessons, {}, {})[0][str(PILOT_ID)])
        return {**result, "preview": True, "placement_available": False, "new_learner": False,
                "review_list": [], "song_suggestions": [],
                "continue_target": {"href": PILOT_HREF, "label": "Preview Unit 1"}}
    now = datetime.now(timezone.utc)
    skills = skill_mastery(db, current_user.id, now)
    reviews = _review_items(lessons, skills)
    user_id = current_user.id
    progress = {row.lesson_id: row for row in db.query(CourseLessonProgress).filter_by(user_id=user_id)}
    lesson_states, frontier = _lesson_path_state(lessons, progress, skills)
    last_review = db.query(CourseLessonAttempt.created_at).filter_by(
        user_id=user_id, step="review_complete").order_by(CourseLessonAttempt.created_at.desc()).first()
    profile = current_user.profile
    offset = resolve_offset(tz_offset_minutes, profile.tz_offset_minutes if profile else None)
    reviewed_today = bool(last_review and local_date(last_review[0], offset) == local_date(now, offset))
    new_learner = _new_course_learner(db, user_id, progress.values(), skills)
    placement_answer = _latest_placement_answer(db, user_id) if course.version == "legacy" else None
    placement_frontier = bool(placement_answer and not _has_lesson_runs(db, user_id)
                              and not db.query(UserExerciseAttempt.id).filter_by(user_id=user_id).first())
    for module in result["modules"]:
        for unit in module["units"]:
            for lesson in unit["lessons"]:
                lesson.update(lesson_states[lesson["id"]])
            unit["passed_count"] = sum(lesson["state"] == "passed" for lesson in unit["lessons"])
    result["continue_target"] = _continue_target(
        lessons[0] if lessons else None, frontier, [] if placement_frontier else reviews, new_learner, reviewed_today,
    )
    result["placement_available"] = course.version == "legacy" and placement_answer is None and course.placement_open(db)
    result["review_list"] = reviews
    result["song_suggestions"] = _song_suggestions(db, lessons, progress)
    result["new_learner"] = new_learner
    return result


@router.get("/lessons/{lesson_id_or_slug}")
def get_course_lesson(
    lesson_id_or_slug: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    course = select_course_path(db, current_user.id)
    lessons = course.lessons
    lesson = next((item for item in lessons if item.slug == lesson_id_or_slug), None)
    if lesson is None and (course.version == "pilot-v1" or lesson_id_or_slug in (PILOT_SLUG, str(PILOT_ID))):
        raise HTTPException(status_code=404, detail="Lesson not found")
    if lesson is None:
        try:
            lesson = next((item for item in lessons if item.id == UUID(lesson_id_or_slug)), None)
        except ValueError:
            pass
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")
    exercises = [{"id": str(item.id), "order_index": item.display_order, "type": item.exercise_type,
                  "payload": (item.content or {}).get("concept", {})} for item in lesson.exercises]
    if course.version == "pilot-v1":
        return {"id": str(lesson.id), "title": lesson.title, "slug": lesson.slug, "lesson_type": "preview",
                "learning_goal": lesson.learning_goal, "status": "available", "exercises": exercises}
    progress = db.query(CourseLessonProgress).filter_by(user_id=current_user.id, lesson_id=lesson.id).first()
    status = progress.status if progress else "locked"
    if status == "locked":
        if not _available(db, current_user.id, lessons, lesson):
            raise HTTPException(status_code=403, detail="Lesson is locked")
        status = "available"
    exercise = lesson.exercises[0] if lesson.exercises else None
    content = (exercise.content or {}) if exercise else {}
    concept = content.get("concept") or {}
    return {
        "id": str(lesson.id), "title": lesson.title, "slug": lesson.slug,
        "lesson_type": lesson.lesson_type,
        "learning_goal": lesson.learning_goal, "display_order": lesson.display_order,
        "status": status, "target_note": concept.get("note"),
        "teaching_text": content.get("teaching_text", "Listen closely, then find the matching key."),
        "rounds": content.get("rounds", {"hear": 1, "find": 5, "name": 3}),
        "options": content.get("name_options", ["C", "D", "E", "F", "G"]),
        "exercise_id": str(exercise.id) if exercise else None,
        "exercises": exercises,
        "song": ({"version": song_version(lesson.song), "id": str(lesson.song.id), "title": lesson.song.title, "bpm": lesson.song.bpm,
                  "time_signature": lesson.song.time_signature, "golden_midi": lesson.song.golden_midi}
                 if lesson.song else None),
        "stars": progress.stars if progress else 0,
        "scoring": {"pass_score": PASS_SCORE, "star_scores": list(STAR_SCORES), "max_score": 1000},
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
    _require_playable(current_user.id, lesson_id_or_slug)
    lessons = select_course_path(db, current_user.id).lessons
    lesson = next((item for item in lessons if item.slug == lesson_id_or_slug), None)
    if lesson is None:
        try:
            lesson = next((item for item in lessons if item.id == UUID(lesson_id_or_slug)), None)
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
            midi = note_name_to_midi(target)
        played_midi = note_name_to_midi(played)
        correct = played == target.rstrip("0123456789").upper() if payload.step in {"name", "note_match"} and played_midi is None else played_midi == midi
    elif payload.step == "pitch_order":
        expected = sorted(concept.get("notes", []))
        try:
            correct = [int(value) for value in played.split(",")] == expected
        except ValueError:
            correct = False
        target = "pitch"
    else:
        correct = _rhythm_correct(concept, payload.tap_errors_ms)
        target = "rhythm"
    db.add(CourseLessonAttempt(
        user_id=current_user.id, lesson_id=lesson.id, step=payload.step,
        target_note=target[:8], played_note=played[:8], correct=correct,
        response_time_ms=payload.response_time_ms,
    ))
    db.commit()
    return {"correct": correct, "target_note": target}


@router.post("/lessons/{lesson_id_or_slug}/standard")
def start_standard(lesson_id_or_slug: str, payload: StartSong, db: Session = Depends(get_db),
                   current_user: User = Depends(get_current_active_student)):
    lesson = get_course_lesson(lesson_id_or_slug, db, current_user)
    song = lesson.get("song")
    if not song or not song["golden_midi"] or payload.version != song["version"]:
        raise HTTPException(409, "Reload the lesson to play the current arrangement.")
    take = CourseSongTake(user_id=current_user.id, lesson_id=UUID(lesson["id"]), version=payload.version,
                          tolerance_ms=payload.tolerance_ms, started_at=datetime.now(timezone.utc))
    db.add(take)
    db.commit()
    return {"take_id": str(take.id)}


class LessonCompleteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    score: Optional[int] = Field(default=None, ge=0, le=1000)
    duration_seconds: Optional[int] = Field(default=None, ge=0, le=6 * 3600)
    performance: Optional[Performance] = None


def _rhythm_correct(concept, errors):
    pattern = concept.get("pattern_beats")
    expected = sum(beat is not None for beat in pattern) if pattern is not None else len(errors)
    return bool(errors) and len(errors) == expected and all(
        abs(error) <= int(concept.get("tolerance_ms", 100)) for error in errors
    )


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _run_window(db: Session, user_id, lesson_id):
    """(start of the current run, earliest answer that still counts toward it)."""
    now = datetime.now(timezone.utc)
    last_run = db.query(CourseLessonRun.created_at).filter_by(user_id=user_id, lesson_id=lesson_id).order_by(
        CourseLessonRun.created_at.desc()).first()
    run_start = _utc(last_run[0]) if last_run else None
    return run_start, max(filter(None, [run_start, now - timedelta(hours=RUN_WINDOW_HOURS)]))


def _drill_run_score(db: Session, user_id, lesson: CurriculumLesson, exercises=None) -> int:
    """Score this run from the first answer to each exercise, or refuse a partial or expired run (409).

    Only lesson-run answers (POST /course/attempts from the lesson screen) may write
    user_exercise_attempts. Review and placement answers write course_lesson_attempts only,
    so they can never enter a run score. A row's credit (0-1) replaces its correct flag when set.
    """
    run_start, since = _run_window(db, user_id, lesson.id)
    exercise_ids = [exercise.id for exercise in (lesson.exercises if exercises is None else exercises)]
    rows = db.query(UserExerciseAttempt).filter(
        UserExerciseAttempt.user_id == user_id, UserExerciseAttempt.exercise_id.in_(exercise_ids),
        *([UserExerciseAttempt.attempted_at > run_start] if run_start else []),
    ).order_by(UserExerciseAttempt.attempted_at).all()
    first: dict = {}
    for row in rows:
        if _utc(row.attempted_at) >= since:
            first.setdefault(row.exercise_id, float(row.correct) if row.credit is None else row.credit)
    if not exercise_ids or len(first) < len(exercise_ids):
        answered_before = {row.exercise_id for row in rows}
        expired = len(answered_before) == len(exercise_ids) and bool(exercise_ids)
        raise HTTPException(status_code=409, detail={
            "code": "run_expired" if expired else "run_incomplete",
            "message": "This run timed out, start again" if expired else "Answer every exercise first",
        })
    return round(sum(first.values()) / len(exercise_ids) * 1000)


def _pilot_scored(exercise) -> bool:
    concept = (exercise.content or {}).get("concept") or {}
    return concept.get("mode") == "scored"


def _require_pilot_learner(user: User):
    if user.id not in settings.COURSE_PILOT_STUDENT_IDS:
        raise HTTPException(status_code=404, detail="Lesson not found")


def _complete_pilot(db: Session, user: User, payload) -> dict:
    """Save a pilot run: score and stars only. No progress row, XP or quests, so it never changes the learner's path."""
    _require_pilot_learner(user)
    lesson = pilot_path().modules[0].units[0].lessons[0]
    score = _drill_run_score(db, user.id, lesson, [exercise for exercise in lesson.exercises if _pilot_scored(exercise)])
    stars = stars_for_score(score)
    db.add(CourseLessonRun(user_id=user.id, lesson_id=PILOT_ID, score=score, stars=stars,
                           duration_seconds=payload.duration_seconds))
    db.commit()
    return {"status": "preview", "score": score, "stars": stars, "passed": score >= PASS_SCORE,
            "pass_score": PASS_SCORE, "xp_awarded": 0, "next_lesson_slug": None}


PILOT_ONSET_WINDOW_MS = 250  # on-screen taps land late; the song player's 150 ms fails most beginners


def _pilot_answer(db: Session, user: User, exercise: CurriculumExercise, answer: str, response_time_ms,
                  onset_errors_ms=()) -> dict:
    """Save the first answer to a scored pilot card in this run; later answers return that verdict unsaved."""
    _require_pilot_learner(user)
    if not _pilot_scored(exercise):
        raise HTTPException(status_code=422, detail="This card is not scored")
    concept = exercise.content["concept"]
    run_start, since = _run_window(db, user.id, PILOT_ID)
    earlier = db.query(UserExerciseAttempt).filter(
        UserExerciseAttempt.user_id == user.id, UserExerciseAttempt.exercise_id == exercise.id,
        *([UserExerciseAttempt.attempted_at > run_start] if run_start else []),
    ).order_by(UserExerciseAttempt.attempted_at).all()
    first = next((row for row in earlier if _utc(row.attempted_at) >= since), None)
    if first is not None:
        return {"id": str(first.id), "is_correct": first.correct, "credit": first.credit,
                "skill_key": first.skill_key, "already_answered": True}
    given = (answer or "").strip().upper()
    if exercise.exercise_type in ("pattern", "falling_phrase"):
        timed = exercise.exercise_type == "falling_phrase"
        targets = [str(note).upper() for note in concept["notes"]]
        played = [note.strip() for note in given.split(",")] if given else []
        if len(played) != len(targets) or (timed and len(onset_errors_ms) != len(targets)):
            raise HTTPException(status_code=422, detail=f"Play all {len(targets)} notes first")
        # A missed note is sent as "-" with any error; a timed note also has to land near the line.
        hits = [note == target and (not timed or abs(error) <= PILOT_ONSET_WINDOW_MS)
                for note, target, error in zip(played, targets, onset_errors_ms if timed else targets)]
        correct, credit = all(hits), sum(hits) / len(hits)
        skill_key = f"{exercise.exercise_type}:{'-'.join(targets)}"
        notes = [CourseLessonAttempt(user_id=user.id, lesson_id=PILOT_ID, step=exercise.exercise_type, target_note=target,
                                     played_note=note[:8], correct=hit) for note, target, hit in zip(played, targets, hits)]
    else:
        target = str(concept["target_note"]).upper()
        correct, credit, skill_key = given == target, None, skill_key_for(exercise.exercise_type, concept)
        notes = [CourseLessonAttempt(user_id=user.id, lesson_id=PILOT_ID, step=exercise.exercise_type, target_note=target,
                                     played_note=given[:8], correct=correct, response_time_ms=response_time_ms)]
    row = UserExerciseAttempt(user_id=user.id, exercise_id=exercise.id, skill_key=skill_key, correct=correct, credit=credit)
    db.add_all([row, *notes])
    db.commit()
    return {"id": str(row.id), "is_correct": correct, "credit": credit, "skill_key": skill_key,
            "notes": [{"target": item.target_note, "played": item.played_note, "correct": item.correct} for item in notes]}


@router.post("/lessons/{lesson_id_or_slug}/complete")
def complete_course_lesson(
    lesson_id_or_slug: str,
    payload: LessonCompleteIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    if lesson_id_or_slug in (PILOT_SLUG, str(PILOT_ID)):
        return _complete_pilot(db, current_user, payload)
    _require_playable(current_user.id, lesson_id_or_slug)
    course = select_course_path(db, current_user.id)
    lessons = course.lessons
    lesson = next((item for item in lessons if item.slug == lesson_id_or_slug), None)
    if lesson is None:
        try:
            lesson = next((item for item in lessons if item.id == UUID(lesson_id_or_slug)), None)
        except ValueError:
            pass
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")
    is_song = lesson.lesson_type == "song" or lesson.song is not None
    performance = payload.performance
    grade = {}
    duration = payload.duration_seconds
    if is_song:
        if payload.score is not None or not performance or not lesson.song:
            raise HTTPException(422, "Start Standard and submit the recorded key presses.")
        takes = db.query(CourseSongTake).filter_by(id=performance.take_id, user_id=current_user.id, lesson_id=lesson.id)
        # Acquire the write lock before reading the receipt, including on SQLite.
        if not takes.update({CourseSongTake.id: CourseSongTake.id}, synchronize_session=False):
            raise HTTPException(404, "Standard attempt not found.")
        take = takes.populate_existing().one()
        evidence = performance.model_dump(mode="json")
        if take.result:
            if take.evidence != evidence:
                raise HTTPException(409, "This attempt was already saved with different presses.")
            return take.result
        song = lesson.song
        age = (datetime.now(timezone.utc) - take.started_at.replace(tzinfo=timezone.utc)).total_seconds()
        if age > RUN_WINDOW_HOURS * 3600 or song_version(song) != take.version:
            raise HTTPException(409, "Attempt expired or song changed. Reload and play again.")
        count_in = song.time_signature["numerator"] * 60000 / song.bpm
        if age * 1000 + 50 < count_in + performance.elapsed_ms:
            raise HTTPException(422, "The count-in and full song must finish before saving.")
        golden = song.golden_midi
        grade = score_performance(golden, performance, take.tolerance_ms)
        duration = round(performance.elapsed_ms / 1000)
        # Serialize distinct takes for the same learner before calculating first-pass rewards.
        db.query(User.id).filter_by(id=current_user.id).with_for_update().one()
    elif performance:
        raise HTTPException(422, "Standard attempts are for song lessons only.")
    progress = _progress(db, current_user.id, lesson, "available" if lessons[0].id == lesson.id else "locked")
    if progress.status == "locked" and not _available(db, current_user.id, lessons, lesson):
        raise HTTPException(status_code=403, detail="Lesson is locked")
    state = ensure_gamification(db, current_user.id)
    if is_song:
        score = grade["score"]
        for note, result in zip(golden, grade["note_results"]):
            outcome = result["outcome"]
            db.add(CourseLessonAttempt(user_id=current_user.id, lesson_id=lesson.id, step="song",
                                       target_note=pitch_name(note["midi"]), correct=outcome in {"correct", "early", "late"},
                                       played_note=result["played"] if outcome == "wrong" else outcome))
    elif course.version == "legacy":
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
    placed_only = progress.placed_at is not None and progress.completed_at is None
    next_lesson = lessons[lessons.index(lesson) + 1] if lessons.index(lesson) + 1 < len(lessons) else None
    next_progress = db.query(CourseLessonProgress).filter_by(user_id=current_user.id, lesson_id=next_lesson.id).first() if next_lesson else None
    newly_unlocked = passed and not was_completed and not (next_progress and next_progress.status != "locked")
    previous_stars = progress.stars
    # "completed" means passed; rows completed before the pass rule keep it, so nothing relocks.
    if passed:
        progress.status = "completed"
        progress.completed_at = datetime.now(timezone.utc)
    elif not was_completed:
        progress.status = "available"
    first_pass = passed and (not was_completed or placed_only)
    progress.attempts += 1
    progress.best_score = max(progress.best_score or 0, score)
    progress.stars = max(progress.stars, stars)
    db.add(CourseLessonRun(id=performance.take_id if performance else uuid4(), user_id=current_user.id, lesson_id=lesson.id, score=score, stars=stars,
                           duration_seconds=duration))
    xp_awarded = (20 if is_song else 10) * first_pass + max(0, progress.stars - previous_stars) * 5
    state.xp += xp_awarded
    # Every finished run, failed ones included, counts toward the day's drill or song quest; "lesson" counts first passes.
    update_quests(state, {"xp": xp_awarded, "song": int(is_song), "drill": int(not is_song),
                          "lesson": int(first_pass), "stars": max(0, progress.stars - previous_stars) if is_song else 0})
    response = {**grade, "status": progress.status, "score": score, "stars": stars, "best_stars": progress.stars,
            "passed": passed, "pass_score": PASS_SCORE, "xp_awarded": xp_awarded,
            "placement_kept": placed_only and not passed,
            "best_score": progress.best_score, "next_lesson_slug": next_lesson.slug if next_lesson else None,
            "next_unlocked": bool(next_lesson) and (was_completed or passed or bool(next_progress and next_progress.status != "locked")),
            "unlocked_song_label": _lesson_label(next_lesson) if newly_unlocked and next_lesson and next_lesson.lesson_type == "song" else None}
    if is_song:
        take.evidence, take.result = evidence, response
    db.commit()
    return response


@router.post("/lessons/{lesson_slug}/coach")
async def coach_lesson_run(lesson_slug: str, db: Session = Depends(get_db),
                           current_user: User = Depends(get_current_active_student)):
    """Coach feedback for the learner's latest saved run, built only from what the server saved for that run."""
    _require_playable(current_user.id, lesson_slug)
    from app.services.ai_coach.coaching_service import EXERCISE_WORDS, coach_message
    lesson = db.query(CurriculumLesson).filter_by(slug=lesson_slug).first()
    runs = db.query(CourseLessonRun).filter_by(user_id=current_user.id, lesson_id=lesson.id).order_by(
        CourseLessonRun.created_at.desc()).limit(2).all() if lesson else []
    if not runs:
        raise HTTPException(status_code=404, detail="Finish this lesson first.")
    run = runs[0]
    facts = {"score": run.score, "passed": run.score >= PASS_SCORE, "pass_score": PASS_SCORE, "missed_skills": []}
    window = [CourseLessonAttempt.created_at <= run.created_at,
              *([CourseLessonAttempt.created_at > runs[1].created_at] if len(runs) > 1 else [])]
    if lesson.lesson_type == "song" or lesson.song is not None:
        notes = db.query(CourseLessonAttempt).filter(
            CourseLessonAttempt.user_id == current_user.id, CourseLessonAttempt.lesson_id == lesson.id,
            CourseLessonAttempt.step == "song", *window).order_by(CourseLessonAttempt.created_at).all()
        played = [row.played_note for row in notes]
        facts["song"] = {"missed": played.count("missed"), "early": played.count("early"), "late": played.count("late"),
                         "wrong_pairs": [[row.target_note, row.played_note] for row in notes if not row.correct
                                         and row.played_note not in {"early", "late", "missed", "wrong"}][:10]}
    else:
        rows = db.query(UserExerciseAttempt).filter(
            UserExerciseAttempt.user_id == current_user.id,
            UserExerciseAttempt.exercise_id.in_([exercise.id for exercise in lesson.exercises]),
            UserExerciseAttempt.attempted_at <= run.created_at,
            *([UserExerciseAttempt.attempted_at > runs[1].created_at] if len(runs) > 1 else []),
        ).order_by(UserExerciseAttempt.attempted_at).all()
        first = {}
        for row in rows:
            first.setdefault(row.exercise_id, row)
        for row in first.values():
            if not row.correct:
                kind, _, target = row.skill_key.partition(":")
                label = RHYTHM_SKILLS.get(row.skill_key) or f"{EXERCISE_WORDS.get(kind, kind)} {target}".strip()
                if label not in facts["missed_skills"]:
                    facts["missed_skills"].append(label)
    return await coach_message(facts)


@router.get("/gamification")
def get_gamification(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
    tz_offset_minutes: Optional[int] = Query(None),
):
    _require_playable(current_user.id)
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
    _require_playable(current_user.id)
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
    if exercise is not None and exercise.lesson_id == PILOT_ID:
        return _pilot_answer(db, current_user, exercise, payload.answer_given, payload.response_time_ms, payload.tap_errors_ms)
    _require_playable(current_user.id)
    if exercise is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Exercise not found")
    concept = (exercise.content or {}).get("concept") or {}
    exercise_type = exercise.exercise_type.lower()
    if exercise_type in {"locate_note", "note_match", "create_note", "ear_identify", "rhythm_tap", "pitch_order"}:
        lessons = select_course_path(db, current_user.id).lessons
        lesson = exercise.lesson
        progress = _progress(db, current_user.id, lesson, "available" if lessons and lessons[0].id == lesson.id else "locked")
        if progress.status == "locked" and not _available(db, current_user.id, lessons, lesson):
            raise HTTPException(status_code=403, detail="Lesson is locked")
        if exercise_type == "ear_identify":
            expected = str(concept.get("correct_note", ""))
            correct = bool(expected) and (payload.answer_given or "").strip().upper() == expected.upper()
        elif exercise_type == "rhythm_tap":
            correct = _rhythm_correct(concept, payload.tap_errors_ms)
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
    course = select_course_path(db, current_user.id)
    if course.version == "pilot-v1":
        return []
    return _review_items(course.lessons, skill_mastery(db, current_user.id, datetime.now(timezone.utc)))


def _review_items(lessons, skills):
    lesson_for_note = {}
    for lesson in lessons:
        for exercise in lesson.exercises:
            concept = (exercise.content or {}).get("concept") or {}
            target = concept.get("target_note") or concept.get("note") or concept.get("correct_note")
            note = pitch_name(note_name_to_midi(target)) if isinstance(target, str) else None
            if note:
                lesson_for_note.setdefault(note, lesson)

    reviews = []
    for key, skill in skills.items():
        if not skill["review_due"]:
            continue
        lesson = next((item for item in lessons if item.slug == key), None) or lesson_for_note.get(key)
        reviews.append({
            **skill, "skill_key": key, "attempt_count": skill["answer_count"],
            "lesson_slug": lesson.slug if lesson else None,
            "unit_slug": lesson.unit.slug if lesson else None,
            "unit_title": lesson.unit.title if lesson else None,
        })
    return sorted(reviews, key=lambda item: (item["strength"], item["skill_key"]))


@router.post("/review")
def start_review(db: Session = Depends(get_db), current_user: User = Depends(get_current_active_student)):
    course = select_course_path(db, current_user.id)
    if course.version == "pilot-v1":
        return {"token": None, "rounds": [], "preview_href": PILOT_HREF}
    lessons = course.lessons
    now = datetime.now(timezone.utc)
    reviews = _review_items(lessons, skill_mastery(db, current_user.id, now))
    by_slug = {lesson.slug: lesson for lesson in lessons}
    rounds = []
    for item in reviews[:REVIEW_FOCUS]:  # drill only the weakest few at a time (reviews are sorted weakest first)
        key = item["skill_key"]
        lesson = by_slug.get(item["lesson_slug"]) or lessons[0]
        if key in RHYTHM_SKILLS:
            for exercise in lesson.exercises:
                if exercise.exercise_type == "rhythm_tap":
                    rounds.append({"lesson_id": str(lesson.id), "target": "rhythm", "type": "rhythm_tap",
                                   "label": item["label"], "payload": (exercise.content or {}).get("concept", {})})
        else:
            rounds.extend({"lesson_id": str(lesson.id), "target": key, "type": kind, "label": "Find the note" if kind == "find" else "Name the note"}
                          for kind in ("find", "name"))
    token = jwt.encode({"sub": str(current_user.id), "type": "course_review", "jti": str(uuid4()),
                        "exp": int((now + timedelta(hours=RUN_WINDOW_HOURS)).timestamp()), "rounds": rounds},
                       settings.SECRET_KEY, algorithm=settings.ALGORITHM) if rounds else None
    return {"token": token, "rounds": rounds}


class ReviewAnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(max_length=100_000)
    index: int = Field(ge=0)
    played_note: str = Field(default="", max_length=120)
    tap_errors_ms: List[FiniteFloat] = Field(default_factory=list, max_length=32)


@router.post("/review/answer")
def answer_review(payload: ReviewAnswerIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_student)):
    _require_playable(current_user.id)
    try:
        plan = jwt.decode(payload.token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=400, detail="This review expired. Start a new review.")
    if plan.get("sub") != str(current_user.id) or plan.get("type") != "course_review" or payload.index >= len(plan["rounds"]):
        raise HTTPException(status_code=400, detail="Invalid review round.")
    namespace = UUID(plan["jti"])
    row_id = uuid5(namespace, str(payload.index))
    existing = db.get(CourseLessonAttempt, row_id)
    if existing:
        return {"correct": existing.correct}
    if payload.index and not db.get(CourseLessonAttempt, uuid5(namespace, str(payload.index - 1))):
        raise HTTPException(status_code=409, detail="Finish the previous review round first.")
    # The signed plan pins the selected lesson even if publication changes during a review.
    round_data = plan["rounds"][payload.index]
    target = round_data["target"]
    played = payload.played_note.strip().upper()
    if target == "rhythm":
        correct = _rhythm_correct(round_data["payload"], payload.tap_errors_ms)
    else:
        correct = note_name_to_midi(played) == note_name_to_midi(target)
    db.add(CourseLessonAttempt(id=row_id, user_id=current_user.id, lesson_id=UUID(round_data["lesson_id"]),
                               step="review_complete" if payload.index == len(plan["rounds"]) - 1 else "review",
                               target_note=target, played_note=played[:8], correct=correct, created_at=datetime.now(timezone.utc)))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.get(CourseLessonAttempt, row_id)
        if existing is None:
            raise
        correct = existing.correct
    return {"correct": correct}


@router.post("/placement")
def start_placement(db: Session = Depends(get_db), current_user: User = Depends(get_current_active_student)):
    user_id = current_user.id
    _require_playable(user_id)
    course = select_course_path(db, user_id)
    lessons = course.lessons
    if course.version != "legacy" or not course.placement_open(db):
        raise HTTPException(status_code=409, detail="Placement is closed once you have passed a lesson after Unit 1.")
    previous = _latest_placement_answer(db, user_id)
    by_slug = {lesson.slug: lesson for lesson in lessons}
    rounds = []
    for unit in range(1, PLACEMENT_UNIT_LIMIT + 1):
        lesson = by_slug.get(f"s1-u{unit}-drills")
        if lesson is None or f"s1-u{unit}-song" not in by_slug:
            raise HTTPException(status_code=409, detail="This unit is missing placement exercises.")
        exercise_types = ("rhythm_tap",) if lesson.slug in RHYTHM_SKILLS else ("locate_note", "note_match")
        for exercise_type in exercise_types:
            exercise = next((e for e in lesson.exercises if e.exercise_type == exercise_type), None)
            if exercise is None:
                raise HTTPException(status_code=409, detail="This unit is missing placement exercises.")
            concept = (exercise.content or {}).get("concept", {})
            target = "rhythm" if exercise_type == "rhythm_tap" else pitch_name(concept.get("target_midi"))
            if target is None:
                raise HTTPException(status_code=409, detail="This exercise is missing its target note.")
            rounds.append({"unit": unit, "lesson_id": str(lesson.id), "target": target,
                           "exercise": {"id": str(exercise.id), "type": exercise_type, "payload": concept}})
    now = datetime.now(timezone.utc)
    token = jwt.encode({"sub": str(user_id), "type": "course_placement", "jti": str(uuid4()), "rounds": rounds,
                        "previous": str(previous.id) if previous else None,
                        "exp": int((now + timedelta(hours=RUN_WINDOW_HOURS)).timestamp())},
                       settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return {"token": token, "rounds": rounds}


@router.post("/placement/answer")
def answer_placement(payload: ReviewAnswerIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_student)):
    _require_playable(current_user.id)
    try:
        plan = jwt.decode(payload.token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=400, detail="This check expired. Start a new placement check.")
    user_id = current_user.id
    if plan.get("sub") != str(user_id) or plan.get("type") != "course_placement" or payload.index >= len(plan["rounds"]):
        raise HTTPException(status_code=400, detail="Invalid placement question.")
    # Serialize concurrent answers before comparing the last saved question.
    if db.get_bind().dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    else:
        db.query(User.id).filter(User.id == user_id).with_for_update().one()
    course = select_course_path(db, user_id)
    if not course.placement_open(db):
        raise HTTPException(status_code=409, detail="Placement is closed once you have passed a lesson after Unit 1.")
    namespace = UUID(plan["jti"])
    question = plan["rounds"][payload.index]
    row_id = uuid5(namespace, str(payload.index))
    last_question = payload.index == len(plan["rounds"]) - 1
    existing = db.get(CourseLessonAttempt, row_id)
    if existing:
        correct = existing.correct
    else:
        previous = _latest_placement_answer(db, user_id)
        expected_previous = str(uuid5(namespace, str(payload.index - 1))) if payload.index else plan["previous"]
        if (str(previous.id) if previous else None) != expected_previous or (payload.index and not previous.correct):
            raise HTTPException(status_code=409, detail="Start a new check or finish the previous question first.")
        target = question["target"]
        played = payload.played_note.strip().upper()
        correct = (_rhythm_correct(question["exercise"]["payload"], payload.tap_errors_ms) if target == "rhythm"
                   else note_name_to_midi(played) == note_name_to_midi(target))
        now = datetime.now(timezone.utc)
        db.add(CourseLessonAttempt(id=row_id, user_id=user_id, lesson_id=UUID(question["lesson_id"]),
                                   step="placement", target_note=target, played_note=played[:8],
                                   correct=correct, created_at=now))
        if not correct or last_question:
            placed_count = question["unit"] if correct else question["unit"] - 1
            placed_slugs = {f"s1-u{unit}-{kind}" for unit in range(1, placed_count + 1) for kind in ("drills", "song")}
            for row in db.query(CourseLessonProgress).filter_by(user_id=user_id).filter(CourseLessonProgress.placed_at.isnot(None)):
                row.placed_at = None
                if row.completed_at is None and row.status == "completed":
                    row.status = "locked"
            for lesson in course.lessons:
                if lesson.slug in placed_slugs:
                    row = _progress(db, user_id, lesson)
                    row.status = "completed"
                    row.placed_at = now
    db.commit()
    start_unit = question["unit"] + int(correct) if not correct or last_question else None
    return {"correct": correct, "start_unit": start_unit,
            "href": f"/course/lessons/s1-u{start_unit}-drills" if start_unit is not None else None}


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
    if current_user.id in settings.COURSE_PILOT_STUDENT_IDS:
        return {"items": []}
    return {"items": generate_targeted_practice(db, user_id=current_user.id)}
