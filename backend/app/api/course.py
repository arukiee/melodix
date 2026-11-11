from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_student
from app.core.database import get_db
from app.models.course_learning import CourseConfusionPair, CourseLearnerItem
from app.models.user import User
from app.services.course_learning import record_attempt

router = APIRouter(prefix="/course", tags=["course"])


class CourseAttemptIn(BaseModel):
    lesson_id: UUID
    exercise_id: UUID
    item_key: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=50)
    exercise_type: str = Field(min_length=1, max_length=50)
    input_source: str = Field(pattern="^(on_screen|midi|microphone)$")
    expected_answer: str = Field(min_length=1, max_length=120)
    given_answer: Optional[str] = Field(default=None, max_length=120)
    actual_notes: List[dict] = []
    response_time_ms: Optional[int] = Field(default=None, ge=0)
    hints_used: int = Field(default=0, ge=0)
    replays_used: int = Field(default=0, ge=0)


@router.post("/attempts")
def submit_course_attempt(
    payload: CourseAttemptIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    attempt = record_attempt(
        db,
        user_id=current_user.id,
        lesson_id=payload.lesson_id,
        exercise_id=payload.exercise_id,
        item_key=payload.item_key,
        category=payload.category,
        exercise_type=payload.exercise_type,
        input_source=payload.input_source,
        expected_answer=payload.expected_answer,
        given_answer=payload.given_answer,
        actual_notes=payload.actual_notes,
        response_time_ms=payload.response_time_ms,
        hints_used=payload.hints_used,
        replays_used=payload.replays_used,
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
