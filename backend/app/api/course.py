from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_student
from app.core.database import get_db
from app.models.course_learning import CourseConfusionPair, CourseLearnerItem
from app.models.curriculum import CurriculumExercise
from app.models.user import User
from app.services.course_learning import evaluate_course_attempt, record_attempt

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
    evaluated = evaluate_course_attempt(
        expected_identity=expected_identity,
        expected_note=expected_note,
        answer_given=payload.answer_given,
        notes_played=payload.notes_played,
        response_time_ms=payload.response_time_ms,
        baseline_ms=None,
        hints_used=payload.hints_used,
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
    return {
        "weak_items": [
            {"item_key": item.item_key, "category": item.category, "mastery": item.mastery, "due_at": item.due_at}
            for item in items
        ],
        "confusion_pairs": [
            {"expected": pair.expected_item, "answered": pair.answered_item, "count": pair.count}
            for pair in confusions
        ],
    }


@router.get("/targeted-practice")
def targeted_practice(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    """Return deterministic drills for due or repeatedly confused note identities."""
    weak_items = db.query(CourseLearnerItem).filter(
        CourseLearnerItem.user_id == current_user.id,
        CourseLearnerItem.mastery < 0.8,
    ).order_by(CourseLearnerItem.mastery.asc(), CourseLearnerItem.due_at.asc()).limit(10).all()
    confusions = db.query(CourseConfusionPair).filter(
        CourseConfusionPair.user_id == current_user.id,
    ).order_by(CourseConfusionPair.count.desc()).limit(10).all()
    exercises = db.query(CurriculumExercise).all()
    selected: dict[str, dict] = {}
    for pair in confusions:
        selected.setdefault(pair.expected_item.upper(), {
            "reason": f"Often confused with {pair.answered_item}",
            "count": pair.count,
        })
    for item in weak_items:
        selected.setdefault(item.item_key.upper(), {
            "reason": "Low mastery",
            "count": item.incorrect_count,
        })
    drills = []
    for exercise in exercises:
        concept = (exercise.content or {}).get("concept") or {}
        identity = str(concept.get("pitch_class") or "").upper()
        if identity in selected:
            drills.append({
                "exercise_id": str(exercise.id),
                "title": exercise.title,
                "exercise_type": exercise.exercise_type,
                **selected[identity],
            })
    return {"items": drills[:10], "generated_at": datetime.now(timezone.utc)}
