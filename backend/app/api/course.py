from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_student
from app.core.database import get_db
from app.models.course_learning import CourseAttempt, CourseConfusionPair, CourseLearnerItem
from app.models.curriculum import CurriculumExercise
from app.models.user import User
from app.services.course_learning import baseline_ms_for_item, evaluate_course_attempt, record_attempt
from app.services.targeted_practice import generate_targeted_practice

router = APIRouter(prefix="/course", tags=["course"])


class CourseAttemptIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    exercise_id: UUID
    answer_given: Optional[str] = Field(default=None, max_length=120)
    notes_played: List[dict] = []
    input_source: str = Field(pattern="^(on_screen|midi|microphone)$")
    response_time_ms: Optional[int] = Field(default=None, ge=0)
    hints_used: int = Field(default=0, ge=0)
    replays_used: int = Field(default=0, ge=0)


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
    return {
        "id": str(attempt.id),
        "is_correct": attempt.is_correct,
        "error_type": attempt.error_type,
    }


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
